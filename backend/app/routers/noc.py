"""M8 AI Fire NOC plan analysis behind the existing Goa Online portal (RFP N01–N07)."""
import random
from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..ai import noc_engine, rules_goa
from ..db import get_db
from ..models import AiRun, Integration, IntegrationLog, NocAnalysis, NocApplication, NocFinding, PlanFile, Station, User
from ..security import audit, notify, require_module
from ..util import ser, sha256

router = APIRouter(prefix="/api/noc", tags=["M8 AI fire NOC"])
M = require_module("M8")


def _app(db, aid) -> NocApplication:
    a = db.get(NocApplication, aid)
    if not a:
        raise HTTPException(404, "Application not found")
    return a


def _latest(db, aid):
    return db.query(NocAnalysis).filter_by(application_id=aid).order_by(NocAnalysis.id.desc()).first()


@router.get("/applications")
def applications(status: str | None = None, db: Session = Depends(get_db), u: User = Depends(M)):
    q = db.query(NocApplication)
    if status:
        q = q.filter_by(status=status)
    st = {s.id: s.name for s in db.query(Station).all()}
    out = []
    for a in q.order_by(NocApplication.priority.asc(), NocApplication.received_at.desc()):
        an = _latest(db, a.id)
        out.append({**ser(a), "station_name": st.get(a.station_id), "summary": an.summary if an else None,
                    "analysis_status": an.status if an else None, "versions": db.query(PlanFile).filter_by(application_id=a.id).count()})
    return out


@router.get("/rulepack")
def rulepack(u: User = Depends(M)):
    return {"version": rules_goa.RULEPACK_VERSION, "categories": rules_goa.CATEGORY_TO_OCCUPANCY,
            "occupancies": rules_goa.OCCUPANCY_NAMES, "parameters": {k: {"definition": d, "unit": un} for k, (d, un) in rules_goa.PARAMETERS.items()},
            "rules": [{k: r[k] for k in ("id", "group", "title", "source", "severity", "param", "op", "unit")} for r in rules_goa.RULES]}


@router.get("/stats")
def stats(db: Session = Depends(get_db), u: User = Depends(M)):
    by_status = dict(db.query(NocApplication.status, func.count()).group_by(NocApplication.status).all())
    common = db.query(NocFinding.title, func.count()).filter(NocFinding.result == "fail").group_by(NocFinding.title).order_by(func.count().desc()).limit(8).all()
    return {"by_status": by_status, "common_violations": [{"title": t, "count": n} for t, n in common]}


@router.post("/sync")
def sync_from_portal(db: Session = Depends(get_db), u: User = Depends(M)):
    """Simulated Goa Online connector: pulls a newly submitted application with its plan set."""
    from ..seed import NOC_SPECS, make_plan_pdf, name
    sp = dict(random.choice(NOC_SPECS))
    n = db.query(NocApplication).count() + 4101
    sp["name"] = f"{sp['name'].split()[0]} {random.choice(['Heights', 'Plaza', 'Towers', 'Enclave', 'Arcade'])} {n % 97}"
    sp["road"] = random.choice([4.0, 5.0, 6.0, 7.5, 9.0])
    sp["setback"] = random.choice([3.0, 4.5, 6.0])
    sp["stairs"] = random.choice([1, 2, 2])
    st = db.query(Station).filter_by(code=sp["station"]).first()
    a = NocApplication(portal_ref=f"GOAONLINE/DFES/NOC/{date.today().year}/{n}", applicant=f"{name()} for {sp['name']}", source="goa_online",
                       establishment_category=sp["cat"], occupancy_class=rules_goa.CATEGORY_TO_OCCUPANCY[sp["cat"]],
                       building_name=sp["name"], address=f"Survey No. {sp['survey']}, {sp['village']}, Goa", station_id=st.id,
                       lat=st.lat, lon=st.lon, height_m=sp["height"], floors=sp["floors"], basements=sp["basements"],
                       plot_area_sqm=sp["plot"], status="received", due_by=date.today() + timedelta(days=10))
    a.original_values = {"establishment_category": a.establishment_category, "height_m": a.height_m, "floors": a.floors,
                         "basements": a.basements, "mixed_uses": [], "source": "Goa Online (as submitted)"}
    db.add(a)
    db.flush()
    import fitz
    pdf = make_plan_pdf(sp)
    db.add(PlanFile(application_id=a.id, version=1, filename=f"plans_{n}_v1.pdf", mime="application/pdf", size=len(pdf),
                    pages=len(fitz.open(stream=pdf, filetype="pdf")), checksum=sha256(pdf), content=pdf,
                    channel="goa_online", uploaded_by="Goa Online", note="Plan set as submitted on Goa Online"))
    i = db.query(Integration).filter_by(code="GOA_ONLINE").first()
    i.last_sync, i.records_last_sync, i.message = datetime.utcnow(), 1, f"Received {a.portal_ref} (simulated connector)"
    db.add(IntegrationLog(integration_code="GOA_ONLINE", outcome="ok", records=1, message=i.message))
    audit(db, u, "portal_sync", "noc_application", a.id)
    db.commit()
    return ser(a)


class AppIn(BaseModel):
    portal_ref: str
    applicant: str
    establishment_category: str
    building_name: str
    address: str
    station_id: int | None = None
    height_m: float | None = None
    floors: int | None = None
    basements: int | None = None
    plot_area_sqm: float | None = None


@router.post("/applications")
def create_app(body: AppIn, db: Session = Depends(get_db), u: User = Depends(M)):
    occ = rules_goa.CATEGORY_TO_OCCUPANCY.get(body.establishment_category)
    if not occ:
        raise HTTPException(400, "Unknown establishment category")
    a = NocApplication(**body.model_dump(), occupancy_class=occ, due_by=date.today() + timedelta(days=15))
    db.add(a)
    audit(db, u, "create", "noc_application", None, ref=body.portal_ref)
    db.commit()
    return ser(a)


ALLOWED = ("application/pdf", "image/png", "image/jpeg")


@router.post("/applications/manual")
async def manual_application(bg: BackgroundTasks, files: list[UploadFile] = File(...), applicant: str = Form(...),
                             building_name: str = Form(...), address: str = Form(...), establishment_category: str = Form(...),
                             station_id: int | None = Form(None), height_m: float | None = Form(None), floors: int | None = Form(None),
                             basements: int | None = Form(None), plot_area_sqm: float | None = Form(None),
                             noc_type: str = Form("initial"), reference: str | None = Form(None), analyse_now: bool = Form(True),
                             mixed_uses: str | None = Form(None), intake_reason: str = Form("Counter submission"),
                             portal_link_ref: str | None = Form(None),
                             db: Session = Depends(get_db), u: User = Depends(M)):
    """V2: register an application received outside Goa Online (counter, email, physical file) with its plans."""
    occ = rules_goa.CATEGORY_TO_OCCUPANCY.get(establishment_category)
    if not occ:
        raise HTTPException(400, "Choose an establishment category from the list")
    mixed = [m.strip() for m in (mixed_uses or "").split("|") if m.strip()]
    if any(m not in rules_goa.CATEGORY_TO_OCCUPANCY for m in mixed):
        raise HTTPException(400, "Mixed uses must be chosen from the building-type list")
    blobs = []
    for f in files:
        data = await f.read()
        mime = f.content_type or "application/pdf"
        if mime not in ALLOWED:
            raise HTTPException(400, f"{f.filename}: upload PDF, PNG or JPG plans only")
        if len(data) > 40 * 1024 * 1024:
            raise HTTPException(413, f"{f.filename}: larger than 40 MB")
        blobs.append((data, mime, f.filename))
    if not blobs:
        raise HTTPException(400, "Attach at least one plan file")
    merged, pages = noc_engine.merge_to_pdf(blobs) if (len(blobs) > 1 or blobs[0][1] != "application/pdf") else (blobs[0][0], None)
    if pages is None:
        import fitz
        pages = len(fitz.open(stream=merged, filetype="pdf"))
    n = db.query(NocApplication).filter_by(source="manual").count() + 1
    ref = reference.strip() if reference and reference.strip() else f"MANUAL/DFES/NOC/{date.today().year}/{n:04d}"
    if db.query(NocApplication).filter_by(portal_ref=ref).first():
        raise HTTPException(409, "An application with this reference already exists")
    st = db.get(Station, station_id) if station_id else None
    a = NocApplication(portal_ref=ref, noc_type=noc_type, applicant=applicant, establishment_category=establishment_category,
                       occupancy_class=occ, building_name=building_name, address=address, station_id=station_id,
                       lat=st.lat if st else None, lon=st.lon if st else None, height_m=height_m, floors=floors, basements=basements,
                       plot_area_sqm=plot_area_sqm, status="received", source="manual", received_by=u.username, assigned_to=u.username,
                       due_by=date.today() + timedelta(days=15), mixed_uses=mixed, intake_reason=intake_reason,
                       portal_link_ref=(portal_link_ref or "").strip() or None)
    a.original_values = {"establishment_category": establishment_category, "height_m": height_m, "floors": floors, "basements": basements,
                         "mixed_uses": mixed, "source": f"Staff upload by {u.username} ({intake_reason})"}
    db.add(a)
    db.flush()
    name = blobs[0][2] if len(blobs) == 1 else f"{building_name.replace(' ', '_')}_plans_combined.pdf"
    db.add(PlanFile(application_id=a.id, version=1, filename=name, mime="application/pdf", size=len(merged), pages=pages,
                    checksum=sha256(merged), content=merged, channel="staff_upload", uploaded_by=u.username,
                    note=f"{len(blobs)} file(s): " + ", ".join(b[2] for b in blobs)))
    audit(db, u, "manual_application", "noc_application", a.id, files=[b[2] for b in blobs], pages=pages)
    an = None
    if analyse_now:
        an = NocAnalysis(application_id=a.id, plan_version=1, status="queued", rulepack_version=rules_goa.RULEPACK_VERSION)
        db.add(an)
        a.status = "analysing"
    db.commit()
    if an:
        bg.add_task(noc_engine.run_analysis, an.id)
    return {**ser(a), "analysis_id": an.id if an else None, "pages": pages, "files": [b[2] for b in blobs]}


@router.get("/applications/{aid}")
def application(aid: int, db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    plans = db.query(PlanFile).filter_by(application_id=aid).order_by(PlanFile.version).all()
    analyses = db.query(NocAnalysis).filter_by(application_id=aid).order_by(NocAnalysis.id.desc()).all()
    latest = analyses[0] if analyses else None
    findings = db.query(NocFinding).filter_by(analysis_id=latest.id).all() if latest else []
    sev = {"high": 0, "medium": 1, "low": 2}
    res = {"fail": 0, "not_assessable": 1, "pass": 2}
    res["needs_info"] = 1
    findings.sort(key=lambda f: (res[f.officer_result or f.result], sev[f.severity], f.group))
    diff = None
    done = [x for x in analyses if x.status == "done"]
    if len(done) >= 2 and done[0].plan_version != done[1].plan_version:
        diff = noc_engine.diff_findings(db.query(NocFinding).filter_by(analysis_id=done[1].id).all(),
                                        db.query(NocFinding).filter_by(analysis_id=done[0].id).all())
    st = db.get(Station, a.station_id) if a.station_id else None
    return {**ser(a), "station_name": st.name if st else None, "occupancy_name": rules_goa.OCCUPANCY_NAMES.get(a.occupancy_class),
            "plans": [ser(p) for p in plans], "analysis": ser(latest),
            "run": ser(db.get(AiRun, latest.ai_run_id)) if latest and latest.ai_run_id else None,
            "findings": [{**ser(f), "effective": f.officer_result or f.result, "plain": rules_goa.plain(ser(f))} for f in findings],
            "history": [{"id": x.id, "plan_version": x.plan_version, "status": x.status, "summary": x.summary,
                         "started_at": x.started_at.isoformat()} for x in analyses], "diff": diff,
            "plans_meta": [{k: v for k, v in ser(p).items() if k != "content"} for p in plans],
            "open_differences": _open_diffs(a, latest), "categories": list(rules_goa.CATEGORY_TO_OCCUPANCY),
            "clearance_blockers": _blockers(a, latest),
            "rulepack_version": rules_goa.RULEPACK_VERSION}


def _open_diffs(a: NocApplication, an: NocAnalysis | None) -> list:
    if not an or not an.summary:
        return []
    res = a.resolutions or {}
    return [d for d in an.summary.get("differences", []) if d["key"] not in res]


def _blockers(a: NocApplication, an: NocAnalysis | None) -> list[str]:
    """What stops a 'clear for site inspection' decision (SME critical 2: flag unresolved differences first)."""
    out = []
    if a.type_status == "unverified":
        out.append("Building type, mixed use, height, floors and basements not yet confirmed by an officer")
    if _open_diffs(a, an):
        out.append("Differences between the application and the drawings are not resolved")
    if an and an.summary and an.summary.get("result_code") == "needs_information":
        out.append("The latest check says 'Needs information' — get the missing plans/particulars and re-run the check")
    return out


class VerifyIn(BaseModel):
    establishment_category: str
    mixed_uses: list[str] = []
    height_m: float | None = None
    floors: int | None = None
    basements: int | None = None
    reason: str | None = None


@router.post("/applications/{aid}/verify")
def verify_type(aid: int, body: VerifyIn, db: Session = Depends(get_db), u: User = Depends(M)):
    """Officer confirms or corrects building use, mixed use, height, floors and basements. Original values are kept."""
    a = _app(db, aid)
    if body.establishment_category not in rules_goa.CATEGORY_TO_OCCUPANCY or any(m not in rules_goa.CATEGORY_TO_OCCUPANCY for m in body.mixed_uses):
        raise HTTPException(400, "Choose building types from the list")
    if a.original_values is None:
        a.original_values = {"establishment_category": a.establishment_category, "height_m": a.height_m, "floors": a.floors,
                             "basements": a.basements, "mixed_uses": a.mixed_uses or [], "source": "as received"}
    new = {"establishment_category": body.establishment_category, "mixed_uses": sorted(set(body.mixed_uses) - {body.establishment_category}),
           "height_m": body.height_m, "floors": body.floors, "basements": body.basements}
    changes = []
    for k, v in new.items():
        old = getattr(a, k) if k != "mixed_uses" else sorted(a.mixed_uses or [])
        if (old or None) != (v or None) and not (old in (0, None) and v in (0, None)):
            changes.append({"field": k, "from": old, "to": v})
    if changes and not (body.reason and len(body.reason.strip()) >= 5):
        raise HTTPException(400, "Give the reason and the source for the correction (e.g. 'section drawing sheet 3', 'site visit')")
    for c in changes:
        setattr(a, c["field"], c["to"])
    a.occupancy_class = rules_goa.CATEGORY_TO_OCCUPANCY[a.establishment_category]
    now = datetime.utcnow()
    if changes:
        a.corrections = list(a.corrections or []) + [{**c, "by": u.username, "at": now.isoformat(), "reason": body.reason} for c in changes]
        res = dict(a.resolutions or {})
        for c in changes:
            key = {"establishment_category": "use", "mixed_uses": "use"}.get(c["field"], c["field"])
            res[key] = {"resolution": "corrected", "by": u.username, "at": now.isoformat(), "note": body.reason}
        a.resolutions = res
    a.type_status = "corrected" if changes or a.type_status == "corrected" else "verified"
    a.verified_by, a.verified_at = u.username, now
    if a.source == "goa_online" and changes:
        db.add(IntegrationLog(integration_code="GOA_ONLINE", outcome="ok", records=1,
                              message=f"{a.portal_ref}: building details corrected by officer ({', '.join(c['field'] for c in changes)}); "
                                      "original portal values retained — correction to be confirmed through the approved portal process (simulated)"))
    audit(db, u, "verify_building_type", "noc_application", aid, changes=[f"{c['field']}: {c['from']} → {c['to']}" for c in changes] or "confirmed")
    db.commit()
    return {"type_status": a.type_status, "changes": changes}


class ResolveIn(BaseModel):
    key: str
    resolution: str  # application_correct|drawing_correct|ask_applicant
    note: str


@router.post("/applications/{aid}/resolve")
def resolve_difference(aid: int, body: ResolveIn, db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    if body.resolution not in ("application_correct", "drawing_correct", "ask_applicant"):
        raise HTTPException(400)
    if len((body.note or "").strip()) < 3:
        raise HTTPException(400, "Add a short note")
    an = _latest(db, aid)
    d = next((x for x in _open_diffs(a, an) if x["key"] == body.key), None)
    if not d:
        raise HTTPException(404, "Difference not found or already resolved")
    if body.resolution == "drawing_correct" and body.key in ("height_m", "floors", "basements"):
        if a.original_values is None:
            a.original_values = {"establishment_category": a.establishment_category, "height_m": a.height_m, "floors": a.floors,
                                 "basements": a.basements, "mixed_uses": a.mixed_uses or []}
        old = getattr(a, body.key)
        new = float(d["drawing"].split()[0]) if body.key == "height_m" else int(d["drawing"])
        setattr(a, body.key, new)
        a.corrections = list(a.corrections or []) + [{"field": body.key, "from": old, "to": new, "by": u.username,
                                                      "at": datetime.utcnow().isoformat(), "reason": f"Drawing sheet {d.get('page') or '?'}: {body.note}"}]
    a.resolutions = {**(a.resolutions or {}), body.key: {"resolution": body.resolution, "by": u.username, "at": datetime.utcnow().isoformat(),
                                                        "note": body.note, "label": d["label"], "declared": d["declared"], "drawing": d["drawing"]}}
    audit(db, u, "resolve_difference", "noc_application", aid, key=body.key, resolution=body.resolution)
    db.commit()
    return {"ok": True, "open": _open_diffs(a, an)}


@router.post("/applications/{aid}/plans")
async def upload_plan(aid: int, bg: BackgroundTasks, files: list[UploadFile] = File(...), note: str | None = Form(None),
                      channel: str = Form("staff_upload"), analyse_now: bool = Form(False), db: Session = Depends(get_db), u: User = Depends(M)):
    """Revised plans for the SAME application: a new version is added; earlier versions and their reviews are kept."""
    a = _app(db, aid)
    blobs = []
    for f in files:
        data = await f.read()
        mime = f.content_type or "application/pdf"
        if mime not in ALLOWED:
            raise HTTPException(400, f"{f.filename}: upload PDF, PNG or JPG plans")
        blobs.append((data, mime, f.filename))
    if not blobs:
        raise HTTPException(400, "Attach the revised plan files")
    if len(blobs) == 1 and blobs[0][1] == "application/pdf":
        import fitz
        data, pages, mime, fname = blobs[0][0], len(fitz.open(stream=blobs[0][0], filetype="pdf")), "application/pdf", blobs[0][2]
    else:
        data, pages = noc_engine.merge_to_pdf(blobs)
        mime, fname = "application/pdf", f"{a.building_name.replace(' ', '_')}_revised.pdf"
    v = (db.query(func.max(PlanFile.version)).filter_by(application_id=aid).scalar() or 0) + 1
    p = PlanFile(application_id=aid, version=v, filename=fname, mime=mime, size=len(data), pages=pages,
                 checksum=sha256(data), content=data, uploaded_by=u.username, channel=channel,
                 note=(note or "").strip() or f"Revised plans ({len(blobs)} file(s))")
    db.add(p)
    a.status = "received"
    audit(db, u, "plan_upload", "noc_application", aid, version=v, files=[b[2] for b in blobs])
    an = None
    if analyse_now:
        an = NocAnalysis(application_id=aid, plan_version=v, status="queued", rulepack_version=rules_goa.RULEPACK_VERSION)
        db.add(an)
        a.status = "analysing"
    db.commit()
    if an:
        bg.add_task(noc_engine.run_analysis, an.id)
    return {**{k: x for k, x in ser(p).items() if k != "content"}, "analysis_id": an.id if an else None}


@router.get("/plans/{pid}/page/{n}")
def plan_page(pid: int, n: int, db: Session = Depends(get_db), u: User = Depends(M)):
    p = db.get(PlanFile, pid)
    if not p:
        raise HTTPException(404)
    return Response(noc_engine.render_page_png(p, n), media_type="image/png")


@router.post("/applications/{aid}/analyse")
def analyse(aid: int, bg: BackgroundTasks, db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    v = db.query(func.max(PlanFile.version)).filter_by(application_id=aid).scalar()
    if not v:
        raise HTTPException(400, "No plan uploaded")
    an = NocAnalysis(application_id=aid, plan_version=v, status="queued", rulepack_version=rules_goa.RULEPACK_VERSION)
    db.add(an)
    a.status = "analysing"
    db.flush()
    audit(db, u, "analyse", "noc_application", aid, plan_version=v)
    db.commit()
    bg.add_task(noc_engine.run_analysis, an.id)
    return ser(an)


@router.get("/analyses/{anid}")
def analysis_status(anid: int, db: Session = Depends(get_db), u: User = Depends(M)):
    an = db.get(NocAnalysis, anid)
    if not an:
        raise HTTPException(404)
    run = db.get(AiRun, an.ai_run_id) if an.ai_run_id else None
    return {**ser(an), "stages": noc_engine.STAGES, "run": ser(run)}


class DecisionIn(BaseModel):
    decision: str  # accepted|rejected|clarify
    remark: str | None = None


@router.post("/findings/{fid}/decide")
def decide(fid: int, body: DecisionIn, db: Session = Depends(get_db), u: User = Depends(M)):
    f = db.get(NocFinding, fid)
    if not f:
        raise HTTPException(404)
    if body.decision not in ("accepted", "rejected", "clarify"):
        raise HTTPException(400)
    if body.decision == "rejected" and not body.remark:
        raise HTTPException(400, "A reason is required to reject an AI finding")
    f.officer_decision, f.officer_remark, f.decided_by, f.decided_at = body.decision, body.remark, u.username, datetime.utcnow()
    an = db.get(NocAnalysis, f.analysis_id)
    app = db.get(NocApplication, an.application_id)
    if app.status == "pre_screened":
        app.status, app.assigned_to = "under_review", u.username
    audit(db, u, "finding_decision", "noc_finding", fid, decision=body.decision)
    db.commit()
    return ser(f)


class OverrideIn(BaseModel):
    result: str  # pass|fail|not_assessable|needs_info
    reason: str


@router.post("/findings/{fid}/override")
def override(fid: int, body: OverrideIn, db: Session = Depends(get_db), u: User = Depends(M)):
    """The officer can change ANY AI result (including passes). The AI result is kept for audit."""
    f = db.get(NocFinding, fid)
    if not f:
        raise HTTPException(404)
    if body.result not in ("pass", "fail", "not_assessable", "needs_info"):
        raise HTTPException(400)
    if len((body.reason or "").strip()) < 3:
        raise HTTPException(400, "A reason is required to change an AI result")
    f.officer_result = None if body.result == f.result else body.result
    f.officer_decision = "accepted" if body.result == "fail" else "clarify" if body.result in ("needs_info", "not_assessable") else "rejected" if f.result != "pass" else None
    f.officer_remark, f.decided_by, f.decided_at = body.reason, u.username, datetime.utcnow()
    an = db.get(NocAnalysis, f.analysis_id)
    app = db.get(NocApplication, an.application_id)
    if app.status == "pre_screened":
        app.status, app.assigned_to = "under_review", u.username
    audit(db, u, "finding_override", "noc_finding", fid, ai_result=f.result, officer_result=body.result, reason=body.reason)
    db.commit()
    return ser(f)


def _note(a, findings, outcome, extra=None):
    eff = lambda f: f.officer_result or f.result
    acc = [f for f in findings if eff(f) == "fail" and f.officer_decision == "accepted"]
    clar = [f for f in findings if f.officer_decision == "clarify" or eff(f) == "needs_info" or (f.officer_decision == "accepted" and eff(f) == "not_assessable")]
    lines = [f"Goa Agni Rakhonn · Goa Fire & Emergency Services — review of {a.portal_ref} ({a.building_name})", ""]
    if outcome == "needs_information":
        an_sum = getattr(a, "_summary", None) or {}
        lines.append("Information required before the plans can be assessed:")
        for n0 in an_sum.get("needs_information", []):
            lines.append(f"- {n0}")
        for k, r in (a.resolutions or {}).items():
            if r.get("resolution") == "ask_applicant":
                lines.append(f"- {r.get('label', k)}: application says {r.get('declared')}, drawings show {r.get('drawing')} — please confirm. {r.get('note') or ''}")
        lines.append("")
    if acc:
        lines.append("Deficiencies to rectify:")
        lines += [f"{n + 1}. {f.title} — {f.correction} [{f.clause}]" + (f" Officer: {f.officer_remark}" if f.officer_remark else "") for n, f in enumerate(acc)]
    if clar:
        lines += ["", "Particulars / clarifications required:"] + [f"- {f.title}: {f.officer_remark or f.correction}" for f in clar]
    if extra:
        lines += ["", extra]
    if outcome == "proceed_to_inspection":
        lines += ["", "Plan scrutiny complete. Site inspection will be scheduled through Goa Online."]
    return "\n".join(lines)


@router.get("/applications/{aid}/return-preview")
def return_preview(aid: int, outcome: str = "shortfall", db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    an = _latest(db, aid)
    if not an or an.status != "done":
        raise HTTPException(400, "Run the analysis first")
    findings = db.query(NocFinding).filter_by(analysis_id=an.id).all()
    a._summary = an.summary
    undecided = [f.title for f in findings if (f.officer_result or f.result) != "pass" and not f.officer_decision]
    if outcome == "needs_information":
        undecided = []
    blockers = _blockers(a, an) if outcome == "proceed_to_inspection" else []
    return {"note": _note(a, findings, outcome), "undecided": undecided, "blockers": blockers,
            "destination": "Goa Online portal (same application)" if a.source == "goa_online" or a.portal_link_ref
            else "Applicant (staff-uploaded application — note printed / emailed by the office)"}


class ReturnIn(BaseModel):
    outcome: str  # shortfall|needs_information|proceed_to_inspection
    note: str | None = None


@router.post("/applications/{aid}/return")
def return_to_portal(aid: int, body: ReturnIn, db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    an = _latest(db, aid)
    if not an or an.status != "done":
        raise HTTPException(400, "Run the analysis first")
    findings = db.query(NocFinding).filter_by(analysis_id=an.id).all()
    a._summary = an.summary
    if body.outcome not in ("shortfall", "needs_information", "proceed_to_inspection"):
        raise HTTPException(400)
    undecided = [f for f in findings if (f.officer_result or f.result) != "pass" and not f.officer_decision]
    if undecided and body.outcome != "needs_information":
        raise HTTPException(409, f"{len(undecided)} findings still need an officer decision")
    if body.outcome == "proceed_to_inspection":
        b = _blockers(a, an)
        if b:
            raise HTTPException(409, "Cannot clear yet: " + "; ".join(b))
    a.portal_note = _note(a, findings, body.outcome, body.note)
    a.status = {"shortfall": "returned_shortfall", "needs_information": "returned_needs_info"}.get(body.outcome, "cleared_for_inspection")
    a.returned_at = datetime.utcnow()
    if a.source == "goa_online" or a.portal_link_ref:
        i = db.query(Integration).filter_by(code="GOA_ONLINE").first()
        i.last_sync, i.records_last_sync = datetime.utcnow(), 1
        i.message = f"Returned {a.portal_ref} as {a.status}; applicant notified via portal SMS/email (simulated)"
        db.add(IntegrationLog(integration_code="GOA_ONLINE", outcome="ok", records=1, message=i.message))
    notify(db, f"NOC {a.portal_ref} returned to Goa Online", a.status.replace("_", " "), "info", "M8")
    audit(db, u, "return_to_portal", "noc_application", aid, outcome=a.status)
    db.commit()
    return ser(a)
