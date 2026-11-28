"""M8 AI Fire NOC plan analysis behind the existing Goa Online portal (RFP N01–N07)."""
import random
from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..ai import noc_engine, rules_goa
from ..db import get_db
from ..models import Integration, IntegrationLog, NocAnalysis, NocApplication, NocFinding, PlanFile, Station, User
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
                    "analysis_status": an.status if an else None})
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
    a = NocApplication(portal_ref=f"GOAONLINE/DFES/NOC/{date.today().year}/{n}", applicant=f"{name()} for {sp['name']}",
                       establishment_category=sp["cat"], occupancy_class=rules_goa.CATEGORY_TO_OCCUPANCY[sp["cat"]],
                       building_name=sp["name"], address=f"Survey No. {sp['survey']}, {sp['village']}, Goa", station_id=st.id,
                       lat=st.lat, lon=st.lon, height_m=sp["height"], floors=sp["floors"], basements=sp["basements"],
                       plot_area_sqm=sp["plot"], status="received", due_by=date.today() + timedelta(days=10))
    db.add(a)
    db.flush()
    pdf = make_plan_pdf(sp)
    db.add(PlanFile(application_id=a.id, version=1, filename=f"plans_{n}_v1.pdf", mime="application/pdf", size=len(pdf), pages=3,
                    checksum=sha256(pdf), content=pdf))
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


@router.get("/applications/{aid}")
def application(aid: int, db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    plans = db.query(PlanFile).filter_by(application_id=aid).order_by(PlanFile.version).all()
    analyses = db.query(NocAnalysis).filter_by(application_id=aid).order_by(NocAnalysis.id.desc()).all()
    latest = analyses[0] if analyses else None
    findings = db.query(NocFinding).filter_by(analysis_id=latest.id).all() if latest else []
    sev = {"high": 0, "medium": 1, "low": 2}
    res = {"fail": 0, "not_assessable": 1, "pass": 2}
    findings.sort(key=lambda f: (res[f.result], sev[f.severity], f.group))
    diff = None
    done = [x for x in analyses if x.status == "done"]
    if len(done) >= 2 and done[0].plan_version != done[1].plan_version:
        diff = noc_engine.diff_findings(db.query(NocFinding).filter_by(analysis_id=done[1].id).all(),
                                        db.query(NocFinding).filter_by(analysis_id=done[0].id).all())
    st = db.get(Station, a.station_id) if a.station_id else None
    return {**ser(a), "station_name": st.name if st else None, "occupancy_name": rules_goa.OCCUPANCY_NAMES.get(a.occupancy_class),
            "plans": [ser(p) for p in plans], "analysis": ser(latest), "findings": [ser(f) for f in findings],
            "history": [{"id": x.id, "plan_version": x.plan_version, "status": x.status, "summary": x.summary,
                         "started_at": x.started_at.isoformat()} for x in analyses], "diff": diff,
            "rulepack_version": rules_goa.RULEPACK_VERSION}


@router.post("/applications/{aid}/plans")
async def upload_plan(aid: int, file: UploadFile = File(...), db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    data = await file.read()
    mime = file.content_type or "application/pdf"
    if mime not in ("application/pdf", "image/png", "image/jpeg"):
        raise HTTPException(400, "Upload PDF, PNG or JPG plans")
    pages = 1
    if mime == "application/pdf":
        import fitz
        pages = len(fitz.open(stream=data, filetype="pdf"))
    v = (db.query(func.max(PlanFile.version)).filter_by(application_id=aid).scalar() or 0) + 1
    p = PlanFile(application_id=aid, version=v, filename=file.filename, mime=mime, size=len(data), pages=pages,
                 checksum=sha256(data), content=data)
    db.add(p)
    a.status = "received"
    audit(db, u, "plan_upload", "noc_application", aid, version=v)
    db.commit()
    return ser(p)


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
    return {**ser(an), "stages": noc_engine.STAGES}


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


class ReturnIn(BaseModel):
    outcome: str  # shortfall|proceed_to_inspection
    note: str | None = None


@router.post("/applications/{aid}/return")
def return_to_portal(aid: int, body: ReturnIn, db: Session = Depends(get_db), u: User = Depends(M)):
    a = _app(db, aid)
    an = _latest(db, aid)
    if not an or an.status != "done":
        raise HTTPException(400, "Run the analysis first")
    findings = db.query(NocFinding).filter_by(analysis_id=an.id).all()
    undecided = [f for f in findings if f.result != "pass" and not f.officer_decision]
    if undecided:
        raise HTTPException(409, f"{len(undecided)} findings still need an officer decision")
    acc = [f for f in findings if f.officer_decision == "accepted" and f.result == "fail"]
    clar = [f for f in findings if f.officer_decision == "clarify" or (f.officer_decision == "accepted" and f.result == "not_assessable")]
    lines = [f"Goa Fire & Emergency Services — review of {a.portal_ref} ({a.building_name})", ""]
    if acc:
        lines.append("Deficiencies to rectify:")
        lines += [f"{n + 1}. {f.title} — {f.correction} [{f.clause}]" + (f" Officer: {f.officer_remark}" if f.officer_remark else "") for n, f in enumerate(acc)]
    if clar:
        lines += ["", "Particulars / clarifications required:"] + [f"- {f.title}: {f.officer_remark or f.correction}" for f in clar]
    if body.note:
        lines += ["", body.note]
    if body.outcome == "proceed_to_inspection":
        lines += ["", "Plan scrutiny complete. Site inspection will be scheduled through Goa Online."]
    a.portal_note = "\n".join(lines)
    a.status = "returned_shortfall" if body.outcome == "shortfall" else "cleared_for_inspection"
    a.returned_at = datetime.utcnow()
    i = db.query(Integration).filter_by(code="GOA_ONLINE").first()
    i.last_sync, i.records_last_sync = datetime.utcnow(), 1
    i.message = f"Returned {a.portal_ref} as {a.status}; applicant notified via portal SMS/email (simulated)"
    db.add(IntegrationLog(integration_code="GOA_ONLINE", outcome="ok", records=1, message=i.message))
    notify(db, f"NOC {a.portal_ref} returned to Goa Online", a.status.replace("_", " "), "info", "M8")
    audit(db, u, "return_to_portal", "noc_application", aid, outcome=a.status)
    db.commit()
    return ser(a)
