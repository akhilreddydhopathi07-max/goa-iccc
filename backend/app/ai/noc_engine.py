"""M8 NOC plan-analysis pipeline: quality gate -> sheet index -> AI extraction -> occupancy mapping -> rule evaluation."""
import io
import logging
from datetime import datetime

from ..db import SessionLocal
from ..models import NocAnalysis, NocApplication, NocFinding, PlanFile
from . import rules_goa
from .llm import AIUnavailable, ai_enabled, complete_json
from .tracker import Tracker

log = logging.getLogger("ai.noc")


SYSTEM = ("You are a fire-safety plan reviewer assisting a designated officer of Goa Fire & Emergency Services. "
          "You read architectural and fire-protection drawings. Report only what is drawn or written on the sheets; "
          "if a value is not shown, return null. Never guess scale. Reply with JSON only.")


def _render(plan: PlanFile, max_pages=6) -> list[tuple[bytes, str]]:
    data = plan.content or b""
    if plan.mime.startswith("image/"):
        return [(data, plan.mime if plan.mime in ("image/png", "image/jpeg") else "image/png")]
    import fitz  # PyMuPDF
    doc = fitz.open(stream=data, filetype="pdf")
    out = []
    for i, page in enumerate(doc):
        if i >= max_pages:
            break
        zoom = min(2.0, 1600 / max(page.rect.width, 1))
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        out.append((pix.tobytes("jpeg"), "image/jpeg"))
    return out


def text_layer_extract(plan: PlanFile) -> tuple[dict, dict]:
    """Fallback when AI vision is unavailable: read values printed in a digital (vector) PDF's text layer.
    Scanned plans have no text layer and stay not-assessable until AI vision is enabled."""
    import re
    if plan.mime != "application/pdf":
        return {}, {}
    import fitz
    pages = [pg.get_text() for pg in fitz.open(stream=plan.content, filetype="pdf")]
    full = "\n".join(pages)
    if len(full.strip()) < 40:
        return {}, {"legible": None, "scale_present": None, "note": "no text layer (scanned plan)"}
    out = {}

    def put(k, v, pg, ev):
        out[k] = {"value": v, "page": pg, "evidence": f"Text on sheet {pg}: '{ev}'", "confidence": 0.7}

    def find(pat, conv=float):
        for i, t in enumerate(pages):
            m = re.search(pat, t)
            if m:
                return conv(m.group(1).replace(",", "")), i + 1, m.group(0)
        return None
    for key, pat, conv in (("access_road_width_m", r"ROAD (\d+(?:\.\d+)?) M WIDE", float),
                           ("max_travel_distance_m", r"TRAVEL DISTANCE (\d+(?:\.\d+)?) M", float),
                           ("building_height_m", r"BUILDING HEIGHT (\d+(?:\.\d+)?) M", float),
                           ("terrace_tank_litres", r"TERRACE FIRE TANK ([\d,]+) L", float),
                           ("underground_tank_litres", r"U/G FIRE WATER TANK ([\d,]+) L", float)):
        r = find(pat, conv)
        if r:
            put(key, *r)
    for i, t in enumerate(pages):
        sb = [float(x) for x in re.findall(r"^(\d+\.\d+) M$", t, re.M)]
        if sb and "SITE PLAN" in t:
            put("min_open_space_around_m", min(sb), i + 1, f"setback {min(sb):.2f} M")
        stairs = set(re.findall(r"STAIRCASE (\d+)", t))
        if stairs:
            put("num_staircases", len(stairs), i + 1, f"{len(stairs)} staircase(s) labelled")
            w = [float(x) for x in re.findall(r"STAIRCASE \d+\s+(\d+\.\d+) M WIDE", t)]
            if w:
                put("min_staircase_width_m", min(w), i + 1, f"staircase {min(w):.2f} M WIDE")
        doors = [float(x) for x in re.findall(r"\bD (\d+\.\d+) M", t)]
        if doors:
            put("min_exit_door_width_m", min(doors), i + 1, f"door {min(doors):.2f} M")
        fl = len(re.findall(r"(GROUND FLOOR|FLOOR \d+)\b", t)) if "SECTION" in t else 0
        if fl:
            put("num_floors", fl, i + 1, f"{fl} floors in section")
            put("num_basements", 1 if "BASEMENT" in t else 0, i + 1, "basement shown" if "BASEMENT" in t else "no basement in section")
    has_legend = "FIRE PROTECTION" in full or "LEGEND" in full
    for key, words in (("wet_riser_provided", ["WET RISER"]), ("fire_alarm_provided", ["SMOKE DETECTOR", "MANUAL CALL"]),
                       ("extinguishers_shown", ["EXTINGUISHER"]), ("exit_signage_shown", ["EXIT SIGN"]),
                       ("fire_lift_provided", ["FIRE LIFT"]), ("sprinklers_provided", ["SPRINKLER"]),
                       ("yard_hydrant_provided", ["YARD HYDRANT"]), ("refuge_area_provided", ["REFUGE AREA"]),
                       ("fire_pump_room_provided", ["FIRE PUMP ROOM"])):
        hit = next(((i + 1, w) for i, t in enumerate(pages) for w in words if w in t), None)
        if hit:
            put(key, True, hit[0], hit[1])
        elif has_legend:
            out[key] = {"value": False, "page": None, "evidence": "Not shown in fire-protection legend or drawings", "confidence": 0.6}
    return out, {"legible": True, "scale_present": "SCALE 1:" in full, "dimensions_present": bool(out)}


def render_page_png(plan: PlanFile, page: int) -> bytes:
    if plan.mime.startswith("image/"):
        return plan.content
    import fitz
    doc = fitz.open(stream=plan.content, filetype="pdf")
    p = doc[max(0, min(page - 1, len(doc) - 1))]
    zoom = min(2.0, 1400 / max(p.rect.width, 1))
    return p.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")


def _prompt(app: NocApplication) -> str:
    params = "\n".join(f"- {k}: {d} (unit: {u})" for k, (d, u) in rules_goa.PARAMETERS.items())
    return f"""Application {app.portal_ref}: {app.building_name}, category "{app.establishment_category}".
Declared: height {app.height_m} m, floors {app.floors}, basements {app.basements}.
The images are the plan sheets in order (sheet 1 = page 1).
Return JSON:
{{"sheets":[{{"page":int,"title":str,"type":"site plan|floor plan|section|elevation|fire layout|other"}}],
 "quality":{{"legible":bool,"scale_present":bool,"dimensions_present":bool,"missing_drawings":[str]}},
 "parameters":{{ "<name>": {{"value": number|boolean|null, "page": int|null, "evidence": "where/what on the sheet", "confidence": 0-1}} }},
 "observations":[{{"text":str,"severity":"high|medium|low","page":int|null}}]}}
Parameters to extract:
{params}
For observations, note other fire-safety concerns visible on the drawings (e.g. dead-end corridors, obstructed exits,
missing fire doors), each tied to a sheet."""


NOC_STAGES = [
    ("receive", "Plan received", "The plan file is registered: where it came from, its size and number of sheets."),
    ("render", "Sheets prepared", "Each sheet is turned into a clear image so it can be read."),
    ("ai_read", "AI reads the drawings", "The AI looks at every sheet and writes down what is drawn and written on it."),
    ("quality", "Drawing quality checked", "Is the drawing readable? Does it have a scale and dimensions? Are any drawings missing?"),
    ("sheets", "Sheets identified", "Each sheet is named: site plan, floor plan, section, and so on."),
    ("extract", "Measurements captured", "Road width, staircases, travel distance, water tanks and fire systems are noted, with the sheet they came from."),
    ("occupancy", "Building classified", "The Goa Online category is converted to the building-code class, and the height is noted."),
    ("rules", "Rules selected and checked", "Only rules that apply to this building are used. Each one is checked against the captured values."),
    ("locate", "Evidence marked on the sheets", "For each finding, the place on the sheet where the value was read is marked."),
    ("report", "Recommendation prepared", "A recommendation is prepared for the designated officer, who makes the decision."),
]
STAGES = [k for k, _, _ in NOC_STAGES]


def locate(plan: PlanFile, page: int | None, evidence: str | None, value: str | None):
    """Find where the quoted evidence sits on the sheet (vector PDFs). Returns normalised [x0,y0,x1,y1] or None."""
    import re
    if not page or plan.mime != "application/pdf" or not plan.content:
        return None
    try:
        import fitz
        doc = fitz.open(stream=plan.content, filetype="pdf")
        if page < 1 or page > len(doc):
            return None
        pg = doc[page - 1]
        quotes = re.findall(r"[\'\"‘“]([^\'\"’”]{3,80})[\'\"’”]", evidence or "")
        cands = quotes + ([value] if value else [])
        for q in cands:
            for variant in (q, q.upper(), q.strip(". ")):
                hits = pg.search_for(variant)
                if hits:
                    r = hits[0]
                    W, H = pg.rect.width, pg.rect.height
                    return [round(r.x0 / W, 4), round(r.y0 / H, 4), round(r.x1 / W, 4), round(r.y1 / H, 4)]
    except Exception:  # noqa: BLE001
        return None
    return None


def merge_to_pdf(files: list[tuple[bytes, str, str]]) -> tuple[bytes, int]:
    """Combine uploaded PDFs/images (bytes, mime, name) into one PDF plan set, in the order given."""
    import fitz
    out = fitz.open()
    for data, mime, name in files:
        if mime == "application/pdf":
            out.insert_pdf(fitz.open(stream=data, filetype="pdf"))
        else:
            img = fitz.open(stream=data, filetype=(mime.split("/")[-1] or "png"))
            pdfbytes = img.convert_to_pdf()
            out.insert_pdf(fitz.open("pdf", pdfbytes))
    return out.tobytes(), len(out)


def run_analysis(analysis_id: int):
    db = SessionLocal()
    tr = None
    try:
        a = db.get(NocAnalysis, analysis_id)
        app = db.get(NocApplication, a.application_id)
        plan = db.query(PlanFile).filter_by(application_id=app.id, version=a.plan_version).one()
        tr = Tracker(db, "M8", "noc_analysis", f"NOC pre-screen — {app.building_name} (plan v{plan.version})", NOC_STAGES,
                     entity="noc_application", entity_id=app.id, user=app.assigned_to)
        a.ai_run_id, a.status = tr.id, "running"
        db.commit()

        def prog(key, pct):
            a.stage, a.progress = key, pct
            db.commit()

        prog("receive", 0.03)
        tr.step("receive", {"File": plan.filename, "Source": "Uploaded manually by officer" if app.source == "manual" else "Goa Online portal",
                            "Sheets": plan.pages, "Size": f"{plan.size / 1024:.0f} KB", "Plan version": plan.version,
                            "Fingerprint (SHA-256)": plan.checksum[:16] + "…"})
        prog("render", 0.08)
        tr.start("render")
        images = _render(plan)
        tr.done("render", {"Sheets prepared": len(images), "Max sheets read": 6,
                           "Format": "PDF pages rendered as images" if plan.mime == "application/pdf" else "Image used as-is"})

        extracted, sheets, observations, quality = {}, [], [], {"legible": None, "scale_present": None}
        prog("ai_read", 0.15)
        tr.start("ai_read")
        engine = None
        if ai_enabled():
            try:
                data, model = complete_json(SYSTEM, _prompt(app), images=images, max_tokens=4000)
                extracted = {k: v for k, v in (data.get("parameters") or {}).items() if k in rules_goa.PARAMETERS}
                sheets, observations = data.get("sheets") or [], data.get("observations") or []
                quality = data.get("quality") or quality
                engine = model
            except AIUnavailable as e:
                a.error = str(e)
        if not extracted:
            tl, tq = text_layer_extract(plan)
            if tl:
                extracted, quality = tl, {**quality, **tq}
                engine = "text-layer reading (AI vision unavailable)"
            else:
                engine = engine or "none — declared application data only"
        a.model = engine
        tr.done("ai_read", {"Reader": engine, "Sheets read": len(images), "Values found": sum(1 for v in extracted.values() if (v or {}).get("value") is not None)},
                note=None if ai_enabled() else "AI key not configured; the text printed on the drawing was read instead.")

        prog("quality", 0.45)
        tr.step("quality", {"Readable": quality.get("legible"), "Scale shown": quality.get("scale_present"),
                            "Dimensions shown": quality.get("dimensions_present"),
                            "Missing drawings": ", ".join(quality.get("missing_drawings") or []) or "None reported"})
        prog("sheets", 0.5)
        tr.step("sheets", {f"Sheet {s0.get('page')}": f"{s0.get('title') or ''} ({s0.get('type') or 'sheet'})" for s0 in sheets}
                or {"Sheets": "Not indexed by the reader"})

        for key, val in (("building_height_m", app.height_m), ("num_floors", app.floors), ("num_basements", app.basements)):
            if (extracted.get(key) or {}).get("value") is None and val is not None:
                extracted[key] = {"value": val, "page": None, "evidence": "Declared in the application form", "confidence": 0.5}
        prog("extract", 0.58)
        cap = {}
        for k, (d, u) in rules_goa.PARAMETERS.items():
            e = extracted.get(k) or {}
            v = e.get("value")
            cap[rules_goa.LABELS.get(k, k)] = ("not found" if v is None else rules_goa.fmt(v, u)) + (f" · sheet {e['page']}" if e.get("page") else "")
        tr.step("extract", cap)

        prog("occupancy", 0.66)
        occ = app.occupancy_class or rules_goa.CATEGORY_TO_OCCUPANCY.get(app.establishment_category, "E")
        ctx = {"occupancy": occ, "declared_height_m": app.height_m,
               "building_height_m": (extracted.get("building_height_m") or {}).get("value") or app.height_m or 0,
               "num_basements": (extracted.get("num_basements") or {}).get("value") or app.basements or 0}
        tr.step("occupancy", {"Goa Online category": app.establishment_category, "Building-code class": f"{occ} — {rules_goa.OCCUPANCY_NAMES.get(occ, occ)}",
                              "Height used": f"{ctx['building_height_m']} m", "Basements used": ctx["num_basements"]})

        prog("rules", 0.75)
        tr.start("rules")
        findings = rules_goa.evaluate(ctx, extracted)
        if quality.get("scale_present") is False:
            for f in findings:
                if f["result"] != "not_assessable" and f["rule_id"] in ("ACC-01", "ACC-02", "EGR-02", "EGR-03", "EGR-04"):
                    f["result"] = "not_assessable"
                    f["correction"] = "Drawing has no scale — dimensional check not assessable. Request a scaled drawing."
        sel = rules_goa.selection(ctx)
        tr.done("rules", {"Rule-pack": rules_goa.RULEPACK_VERSION, "Rules applied": f"{len(sel['applied'])} of {len(rules_goa.RULES)}",
                          "Skipped (not applicable)": "; ".join(f"{x['title']} — only for {x['applies_to']}" for x in sel["skipped"]) or "none",
                          "Pass": sum(f["result"] == "pass" for f in findings), "Fail": sum(f["result"] == "fail" for f in findings),
                          "Cannot check from plan": sum(f["result"] == "not_assessable" for f in findings)})

        prog("locate", 0.88)
        tr.start("locate")
        db.query(NocFinding).filter_by(analysis_id=a.id).delete()
        located = 0
        for f in findings:
            f["bbox"] = locate(plan, f.get("page"), f.get("evidence"), (f.get("extracted_value") or "").split(" ")[0] if f.get("extracted_value") else None)
            located += bool(f["bbox"])
            db.add(NocFinding(analysis_id=a.id, **f))
        tr.done("locate", {"Findings with a sheet reference": sum(1 for f in findings if f.get("page")),
                           "Marked on the sheet": located},
                note=None if located else "Exact positions can only be marked on digital (vector) PDFs.")

        prog("report", 0.96)
        summary = rules_goa.summarise(findings)
        summary["occupancy"] = occ
        summary["occupancy_name"] = rules_goa.OCCUPANCY_NAMES.get(occ, occ)
        a.extracted, a.quality, a.summary = extracted, {**quality, "sheets": sheets, "pages_analysed": len(images)}, summary
        a.ai_observations = observations
        a.status, a.stage, a.progress, a.finished_at = "done", "report", 1.0, datetime.utcnow()
        app.status = "pre_screened"
        app.priority = "high" if summary["fail_by_severity"]["high"] else "normal"
        db.commit()
        tr.step("report", {"Recommendation": summary["recommendation"], "Decided by": "Designated officer (AI only recommends)"})
        tr.finish("done", summary=f"{summary['fail']} fail · {summary['pass']} pass · {summary['not_assessable']} cannot check — {summary['recommendation']}", model=engine)
    except Exception as e:  # noqa: BLE001
        log.exception("NOC analysis failed")
        db.rollback()
        a = db.get(NocAnalysis, analysis_id)
        a.status, a.error = "failed", str(e)
        db.commit()
        if tr:
            try:
                tr.fail(tr.run.current_stage or "report", str(e))
            except Exception:  # noqa: BLE001
                pass
    finally:
        db.close()


def diff_findings(prev: list[NocFinding], curr: list[NocFinding]) -> dict:
    p = {f.rule_id: f.result for f in prev}
    c = {f.rule_id: f.result for f in curr}
    return {
        "resolved": [r for r, res in p.items() if res == "fail" and c.get(r) == "pass"],
        "new": [r for r, res in c.items() if res == "fail" and p.get(r) != "fail"],
        "unchanged_fail": [r for r, res in c.items() if res == "fail" and p.get(r) == "fail"],
    }
