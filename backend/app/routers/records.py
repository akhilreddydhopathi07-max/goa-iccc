"""M2 Digitisation & Document Management (RFP A01, A03, A10, P01, E01, E04, O12)."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..ai.llm import AIUnavailable, ai_enabled, complete_json
from ..db import get_db
from ..models import AiRun, Document, MigrationBatch, Station, User
from ..ai.tracker import Tracker
from ..security import audit, require_module
from ..util import page, ser, sha256

router = APIRouter(prefix="/api/records", tags=["M2 digitisation"])
M = require_module("M2")

EXTRACT_SYS = ("You digitise legacy records of Goa Fire & Emergency Services (registers, service books, logbooks, "
               "incident and inspection reports). Text may be English, Marathi, Konkani or Hindi, handwritten or typed. "
               "Transcribe faithfully; unreadable values are null. Reply with JSON only.")
EXTRACT_PROMPT = """Record type hint: {rt}.
Return JSON: {{"ocr_text": full transcription, "record_type": "personnel|maintenance|incident|inspection|procurement|other",
"language": str, "fields": {{key: value}} (dates as YYYY-MM-DD; names, IDs, vehicle registration, station, amounts),
"unreadable": [field names], "confidence": 0-1,
"evidence": {{field: exact text as written on the page that the value was read from}}}}"""


@router.get("/stats")
def stats(db: Session = Depends(get_db), u: User = Depends(M)):
    b = db.query(func.sum(MigrationBatch.total), func.sum(MigrationBatch.imported), func.sum(MigrationBatch.exceptions)).one()
    by_status = dict(db.query(Document.status, func.count()).group_by(Document.status).all())
    return {"pages_total": b[0] or 0, "pages_imported": b[1] or 0, "exceptions": b[2] or 0, "documents": by_status}


@router.get("/batches")
def batches(db: Session = Depends(get_db), u: User = Depends(M)):
    return [ser(b) for b in db.query(MigrationBatch).order_by(MigrationBatch.id)]


class BatchIn(BaseModel):
    name: str
    record_type: str
    source: str
    years: str | None = None
    total: int = 0
    owner: str | None = None


@router.post("/batches")
def create_batch(body: BatchIn, db: Session = Depends(get_db), u: User = Depends(M)):
    b = MigrationBatch(**body.model_dump())
    db.add(b)
    audit(db, u, "create", "migration_batch", None, name=body.name)
    db.commit()
    return ser(b)


class BatchPatch(BaseModel):
    status: str | None = None
    imported: int | None = None
    exceptions: int | None = None


@router.patch("/batches/{bid}")
def patch_batch(bid: int, body: BatchPatch, db: Session = Depends(get_db), u: User = Depends(M)):
    b = db.get(MigrationBatch, bid)
    if not b:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(b, k, v)
    audit(db, u, "update", "migration_batch", bid, **body.model_dump(exclude_none=True))
    db.commit()
    return ser(b)


@router.get("/documents")
def documents(q: str | None = None, record_type: str | None = None, status: str | None = None, station_id: int | None = None,
              p: int = 1, db: Session = Depends(get_db), u: User = Depends(M)):
    qq = db.query(Document)
    if q:
        qq = qq.filter(or_(Document.title.ilike(f"%{q}%"), Document.ocr_text.ilike(f"%{q}%"), Document.filename.ilike(f"%{q}%")))
    if record_type:
        qq = qq.filter(Document.record_type == record_type)
    if status:
        qq = qq.filter(Document.status == status)
    if station_id:
        qq = qq.filter(Document.station_id == station_id)
    total, items = page(qq.order_by(Document.id.desc()), p, 25)
    st = {s.id: s.name for s in db.query(Station).all()}
    return {"total": total, "items": [{**ser(d), "station_name": st.get(d.station_id)} for d in items]}


DOC_STAGES = [
    ("receive", "Document received", "The original file is stored unchanged with a fingerprint, so it can always be checked later."),
    ("prepare", "Pages prepared", "Each page is turned into an image the AI can read."),
    ("read", "AI reads the page", "The AI transcribes the page: typed or handwritten, English, Marathi, Konkani or Hindi."),
    ("fields", "Fields picked out", "Dates, names, registration numbers and amounts are picked out, with the words they came from."),
    ("verify", "Waiting for staff verification", "A staff member checks every field against the original before it goes into the system."),
]


def _ai_extract(data: bytes, mime: str, rt: str, tr: Tracker | None = None):
    if not ai_enabled():
        if tr:
            tr.skip("prepare", "AI not configured"); tr.skip("read", "AI not configured"); tr.skip("fields", "Manual indexing required")
        return None, None
    images = []
    if mime.startswith("image/"):
        images = [(data, mime if mime in ("image/png", "image/jpeg") else "image/png")]
    elif mime == "application/pdf":
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        for i, pg in enumerate(doc):
            if i >= 4:
                break
            images.append((pg.get_pixmap(matrix=fitz.Matrix(1.6, 1.6)).tobytes("jpeg"), "image/jpeg"))
    else:
        if tr:
            tr.skip("prepare", "File type cannot be read by AI"); tr.skip("read", "—"); tr.skip("fields", "Manual indexing required")
        return None, None
    if tr:
        tr.step("prepare", {"Pages prepared": len(images), "Max pages read": 4})
        tr.start("read")
    try:
        res, model = complete_json(EXTRACT_SYS, EXTRACT_PROMPT.format(rt=rt), images=images, max_tokens=3000)
        if tr:
            tr.done("read", {"Reader": model, "Language": res.get("language") or "—", "Characters transcribed": len(res.get("ocr_text") or ""),
                             "Confidence": f"{round((res.get('confidence') or 0) * 100)}%"})
            ev = res.get("evidence") or {}
            tr.step("fields", {k: f"{v}" + (f'  ← "{ev[k]}"' if ev.get(k) else "") for k, v in (res.get("fields") or {}).items()}
                    or {"Fields": "none found"}, note=("Unreadable: " + ", ".join(res.get("unreadable"))) if res.get("unreadable") else None)
        return res, model
    except AIUnavailable as e:
        if tr:
            tr.fail("read", str(e))
        return None, None


@router.post("/documents")
async def upload(file: UploadFile = File(...), title: str = Form(...), record_type: str = Form("other"),
                 station_id: int | None = Form(None), year: int | None = Form(None), batch_id: int | None = Form(None),
                 db: Session = Depends(get_db), u: User = Depends(M)):
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "File larger than 25 MB")
    mime = file.content_type or "application/octet-stream"
    d = Document(title=title, record_type=record_type, station_id=station_id, year=year, batch_id=batch_id,
                 filename=file.filename, mime=mime, size=len(data), checksum=sha256(data), content=data, created_by=u.username)
    db.add(d)
    db.flush()
    tr = Tracker(db, "M2", "document_ocr", f"Digitise: {title}", DOC_STAGES, entity="document", entity_id=d.id, user=u.username)
    d.ai_run_id = tr.id
    tr.step("receive", {"File": file.filename, "Type": mime, "Size": f"{len(data) / 1024:.0f} KB", "Fingerprint (SHA-256)": d.checksum[:16] + "…"})
    res, model = _ai_extract(data, mime, record_type, tr)
    if tr.run.status == "running":
        tr.step("verify", {"Status": "Awaiting verification" if res else "Manual indexing needed"})
        tr.finish("done", summary=f"{len((res or {}).get('fields') or {})} fields captured", model=model)
    if res:
        d.ocr_text, d.extracted, d.status = res.get("ocr_text"), {**res, "engine": model}, "extracted"
    else:
        d.extracted = {"engine": "none", "note": "AI extraction unavailable — manual indexing required"}
    audit(db, u, "upload", "document", d.id, filename=file.filename)
    db.commit()
    return {**ser(d), "run": ser(tr.run)}


@router.get("/documents/{did}")
def doc(did: int, db: Session = Depends(get_db), u: User = Depends(M)):
    d = db.get(Document, did)
    if not d:
        raise HTTPException(404)
    return {**ser(d), "run": ser(db.get(AiRun, d.ai_run_id)) if d.ai_run_id else None}


@router.get("/documents/{did}/file")
def doc_file(did: int, db: Session = Depends(get_db), u: User = Depends(M)):
    d = db.get(Document, did)
    if not d:
        raise HTTPException(404)
    return Response(d.content or b"", media_type=d.mime, headers={"Content-Disposition": f'inline; filename="{d.filename}"'})


class Verify(BaseModel):
    fields: dict
    status: str = "verified"  # verified|exception
    linked_entity: str | None = None


@router.post("/documents/{did}/verify")
def verify(did: int, body: Verify, db: Session = Depends(get_db), u: User = Depends(M)):
    d = db.get(Document, did)
    if not d:
        raise HTTPException(404)
    ex = dict(d.extracted or {})
    ex["verified_fields"] = body.fields
    d.extracted, d.status, d.verified_by, d.linked_entity = ex, body.status, u.username, body.linked_entity
    audit(db, u, "verify", "document", did, status=body.status)
    db.commit()
    return ser(d)
