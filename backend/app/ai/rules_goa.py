"""Goa NOC rule-pack (M8-F05).

IMPORTANT: values are INDICATIVE, drawn from the general structure of NBC 2016 Part 4 (Fire & Life Safety).
The RFP does not name code editions; GFS must approve the authoritative rule-pack (NBC 2016 Part 4, Goa Land
Development & Building Construction Regulations, Goa Fire Force Rules 1997 App. VI, DFES inspection checklist)
before production use. Each rule declares applicability so only relevant checks run (fixes the Bihar
"1,659 applicable checks / 0.4% determined" problem), and every threshold carries an explicit unit.
"""

RULEPACK_VERSION = "GOA-DEMO-0.1 (indicative, pending GFS approval)"

# Goa Online establishment categories -> NBC occupancy class (indicative mapping, officer can override)
CATEGORY_TO_OCCUPANCY = {
    "Residential building (apartments) above 15 m": "A-4",
    "Hotel / lodging house": "A-5",
    "Educational institution": "B",
    "Hospital / nursing home": "C-1",
    "Assembly hall / auditorium / cinema": "D",
    "Restaurant / eating house (seating above 50)": "D",
    "Office / business building": "E",
    "Shopping mall / mercantile": "F",
    "Factory / industrial establishment": "G",
    "Godown / warehouse": "H",
    "LPG / flammable gas godown": "J",
}

OCCUPANCY_NAMES = {
    "A-4": "Residential — apartment houses", "A-5": "Residential — hotels", "B": "Educational",
    "C-1": "Institutional — hospitals", "D": "Assembly", "E": "Business", "F": "Mercantile",
    "G": "Industrial", "H": "Storage", "J": "Hazardous",
}

# Parameters the AI extracts from plans (name -> definition, unit)
PARAMETERS = {
    "building_height_m": ("Height of building from ground level to top of highest occupiable floor/terrace", "m"),
    "num_floors": ("Number of floors above ground including ground floor", "count"),
    "num_basements": ("Number of basement levels", "count"),
    "num_staircases": ("Number of separate staircases serving upper floors", "count"),
    "min_staircase_width_m": ("Narrowest clear width of any exit staircase flight", "m"),
    "max_travel_distance_m": ("Longest travel distance from any point on a floor to the nearest exit/staircase", "m"),
    "access_road_width_m": ("Clear width of the abutting / approach road giving fire tender access", "m"),
    "min_open_space_around_m": ("Smallest clear open space (setback) around the building available for fire tender movement", "m"),
    "min_exit_door_width_m": ("Narrowest exit door width on escape routes", "m"),
    "refuge_area_provided": ("Refuge area / floor shown on plan", "bool"),
    "wet_riser_provided": ("Wet riser / downcomer shown", "bool"),
    "sprinklers_provided": ("Automatic sprinkler system shown", "bool"),
    "fire_alarm_provided": ("Automatic fire detection and alarm / manual call points shown", "bool"),
    "yard_hydrant_provided": ("Yard / external hydrants shown", "bool"),
    "underground_tank_litres": ("Capacity of underground static fire water tank", "litres"),
    "terrace_tank_litres": ("Capacity of terrace / overhead fire tank", "litres"),
    "fire_lift_provided": ("Fire lift shown", "bool"),
    "fire_pump_room_provided": ("Fire pump room shown", "bool"),
    "extinguishers_shown": ("Portable fire extinguishers marked", "bool"),
    "exit_signage_shown": ("Exit signage / escape route marking shown", "bool"),
}


LABELS = {"building_height_m": "Building height", "num_floors": "Floors", "num_basements": "Basements",
          "num_staircases": "Staircases", "min_staircase_width_m": "Narrowest staircase", "max_travel_distance_m": "Longest travel distance",
          "access_road_width_m": "Approach road width", "min_open_space_around_m": "Open space around building",
          "min_exit_door_width_m": "Narrowest exit door", "refuge_area_provided": "Refuge area", "wet_riser_provided": "Wet riser",
          "sprinklers_provided": "Sprinklers", "fire_alarm_provided": "Fire alarm / detection", "yard_hydrant_provided": "Yard hydrants",
          "underground_tank_litres": "Underground fire tank", "terrace_tank_litres": "Terrace fire tank", "fire_lift_provided": "Fire lift",
          "fire_pump_room_provided": "Fire pump room", "extinguishers_shown": "Extinguishers", "exit_signage_shown": "Exit signs"}


def _h(ctx):
    return ctx.get("building_height_m") or 0


STAIR_WIDTH = {"A-4": 1.25, "A-5": 1.5, "B": 1.5, "C-1": 2.0, "D": 2.0, "E": 1.5, "F": 1.5, "G": 1.5, "H": 1.5, "J": 1.5}
TRAVEL = {"G": 45.0, "J": 22.5}


def _tank_ug(ctx):
    h = _h(ctx)
    return 200000 if h > 45 else 150000 if h > 30 else 75000


def _tank_terrace(ctx):
    return 10000 if _h(ctx) > 30 else 5000


# Each rule: id, group, title, source, severity, param, op (>=,<=,==true,>=count), threshold fn, unit, applies fn, correction
RULES = [
    dict(id="ACC-01", group="Access for fire tenders", title="Approach road width for fire tender access",
         source="NBC 2016 Part 4 — means of access (indicative)", severity="high", param="access_road_width_m",
         op=">=", req=lambda c: 6.0, unit="m", applies=lambda c: _h(c) > 15,
         fix="Widen the approach road / access to at least {req} m clear, free of obstructions, for fire tender movement."),
    dict(id="ACC-02", group="Access for fire tenders", title="Open space around building for fire tender movement",
         source="NBC 2016 Part 4 — open spaces around buildings (indicative)", severity="high", param="min_open_space_around_m",
         op=">=", req=lambda c: 6.0, unit="m", applies=lambda c: _h(c) > 15,
         fix="Provide a clear, motorable open space of at least {req} m around the building (currently {val})."),
    dict(id="EGR-01", group="Means of escape", title="Minimum number of staircases",
         source="NBC 2016 Part 4 — exit requirements (indicative)", severity="high", param="num_staircases",
         op=">=", req=lambda c: 2, unit="count", applies=lambda c: _h(c) > 15,
         fix="Provide at least {req} separate, enclosed exit staircases for a building above 15 m."),
    dict(id="EGR-02", group="Means of escape", title="Minimum staircase width",
         source="NBC 2016 Part 4 — width of staircases by occupancy (indicative)", severity="high", param="min_staircase_width_m",
         op=">=", req=lambda c: STAIR_WIDTH.get(c["occupancy"], 1.5) if _h(c) > 15 or c["occupancy"] != "A-4" else 1.0,
         unit="m", applies=lambda c: True,
         fix="Increase the clear width of every exit staircase to at least {req} m."),
    dict(id="EGR-03", group="Means of escape", title="Maximum travel distance to exit",
         source="NBC 2016 Part 4 — travel distance by occupancy (indicative)", severity="high", param="max_travel_distance_m",
         op="<=", req=lambda c: TRAVEL.get(c["occupancy"][0], 30.0), unit="m", applies=lambda c: True,
         fix="Reduce travel distance to {req} m or less by adding an exit or relocating the staircase (plan shows {val})."),
    dict(id="EGR-04", group="Means of escape", title="Minimum exit door width",
         source="NBC 2016 Part 4 — doorways (indicative)", severity="medium", param="min_exit_door_width_m",
         op=">=", req=lambda c: 1.0, unit="m", applies=lambda c: True,
         fix="Widen exit doors on escape routes to at least {req} m clear."),
    dict(id="EGR-05", group="Means of escape", title="Refuge area for buildings above 24 m",
         source="NBC 2016 Part 4 — refuge areas (indicative)", severity="high", param="refuge_area_provided",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: _h(c) > 24,
         fix="Provide refuge area(s) as required for buildings above 24 m and mark them on the plan."),
    dict(id="SUP-01", group="Fire fighting installations", title="Wet riser / downcomer",
         source="NBC 2016 Part 4 — fire fighting installations (indicative)", severity="high", param="wet_riser_provided",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: _h(c) > 15,
         fix="Show a wet riser with landing valves on every floor and fire service inlet."),
    dict(id="SUP-02", group="Fire fighting installations", title="Automatic sprinkler system",
         source="NBC 2016 Part 4 — sprinklers (indicative)", severity="high", param="sprinklers_provided",
         op="true", req=lambda c: True, unit="bool",
         applies=lambda c: (_h(c) > 15 and c["occupancy"] != "A-4") or _h(c) > 45 or (c.get("num_basements") or 0) > 0,
         fix="Provide automatic sprinklers covering the required floors and all basements."),
    dict(id="SUP-03", group="Detection and alarm", title="Automatic fire detection and alarm",
         source="NBC 2016 Part 4 — detection and alarm (indicative)", severity="medium", param="fire_alarm_provided",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: _h(c) > 15 or c["occupancy"][0] in "CDF",
         fix="Show automatic detection, manual call points and hooters on all floors."),
    dict(id="SUP-04", group="Fire fighting installations", title="Yard hydrants",
         source="NBC 2016 Part 4 — hydrant system (indicative)", severity="medium", param="yard_hydrant_provided",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: _h(c) > 15 or c["occupancy"][0] in "GHJ",
         fix="Show yard hydrants around the building fed from the fire pump."),
    dict(id="SUP-05", group="Water supply", title="Underground static fire water tank capacity",
         source="NBC 2016 Part 4 — water storage (indicative)", severity="high", param="underground_tank_litres",
         op=">=", req=_tank_ug, unit="litres", applies=lambda c: _h(c) > 15,
         fix="Provide an underground fire tank of at least {req:,.0f} litres (plan shows {val})."),
    dict(id="SUP-06", group="Water supply", title="Terrace fire tank capacity",
         source="NBC 2016 Part 4 — water storage (indicative)", severity="medium", param="terrace_tank_litres",
         op=">=", req=_tank_terrace, unit="litres", applies=lambda c: _h(c) > 15,
         fix="Provide a terrace fire tank of at least {req:,.0f} litres."),
    dict(id="SUP-07", group="Fire fighting installations", title="Fire lift",
         source="NBC 2016 Part 4 — fire lifts (indicative)", severity="medium", param="fire_lift_provided",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: _h(c) > 15,
         fix="Designate and show a fire lift with fire-resisting lobby."),
    dict(id="SUP-08", group="Fire fighting installations", title="Fire pump room",
         source="NBC 2016 Part 4 — pumping arrangements (indicative)", severity="medium", param="fire_pump_room_provided",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: _h(c) > 15,
         fix="Show a fire pump room with main, standby and jockey pumps."),
    dict(id="SUP-09", group="First aid fire fighting", title="Portable fire extinguishers",
         source="DFES Fire Safety Audit & Inspection Checklist (indicative)", severity="low", param="extinguishers_shown",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: True,
         fix="Mark portable extinguisher locations on each floor plan."),
    dict(id="SUP-10", group="Means of escape", title="Exit signage",
         source="DFES Fire Safety Audit & Inspection Checklist (indicative)", severity="low", param="exit_signage_shown",
         op="true", req=lambda c: True, unit="bool", applies=lambda c: True,
         fix="Mark illuminated exit signs along all escape routes."),
]


def fmt(v, unit):
    if v is None:
        return None
    if unit == "bool":
        return "Yes" if v else "No"
    if unit == "litres":
        return f"{float(v):,.0f} L"
    if unit == "count":
        return str(int(v))
    return f"{float(v):g} {unit}"


def evaluate(ctx: dict, extracted: dict) -> list[dict]:
    """ctx: occupancy + building facts. extracted: {param: {value, page, evidence, confidence}}."""
    out = []
    for r in RULES:
        if not r["applies"](ctx):
            continue
        e = extracted.get(r["param"]) or {}
        val = e.get("value")
        req = r["req"](ctx)
        base = dict(rule_id=r["id"], group=r["group"], title=r["title"], clause=r["source"], severity=r["severity"],
                    page=e.get("page"), evidence=e.get("evidence"), confidence=e.get("confidence"),
                    required_value=("Required" if r["unit"] == "bool" else f"{'≥' if r['op'] == '>=' else '≤'} {fmt(req, r['unit'])}"),
                    extracted_value=fmt(val, r["unit"]))
        if val is None:
            out.append({**base, "result": "not_assessable",
                        "correction": "Not determinable from the drawings submitted — request the particular or verify on inspection."})
            continue
        try:
            if r["op"] == "true":
                ok = bool(val)
            elif r["op"] == ">=":
                ok = float(val) >= float(req)
            else:
                ok = float(val) <= float(req)
        except (TypeError, ValueError):
            out.append({**base, "result": "not_assessable", "correction": "Extracted value could not be interpreted."})
            continue
        fix = None if ok else r["fix"].format(req=req, val=fmt(val, r["unit"]))
        out.append({**base, "result": "pass" if ok else "fail", "correction": fix})
    # declared-vs-drawing differences are handled as 'Needs information' items by the engine (V2.1)
    return out


def evaluate_mixed(ctx: dict, extracted: dict, occupancies: list[str]) -> list[dict]:
    """Mixed use: apply the rules of every declared/verified use and keep the strictest result per rule."""
    rank = {"fail": 0, "not_assessable": 1, "pass": 2}
    best: dict[str, dict] = {}
    for occ in dict.fromkeys(occupancies):
        for f in evaluate({**ctx, "occupancy": occ}, extracted):
            cur = best.get(f["rule_id"])
            if cur is None or rank[f["result"]] < rank[cur["result"]]:
                best[f["rule_id"]] = f
    return list(best.values())


KEY_DRAWINGS = {"site plan": "Site plan", "floor plan": "Floor plan(s)", "section": "Sectional drawing"}


def summarise(findings: list[dict], needs_info: list[str] | None = None, differences: list[dict] | None = None) -> dict:
    """V2.1 (SME NOC result correction): 'Needs information' when key plans, evidence or building details are missing or disputed."""
    fails = [f for f in findings if f["result"] == "fail"]
    na_high = [f for f in findings if f["result"] == "not_assessable" and f["severity"] == "high"]
    needs = list(needs_info or [])
    if na_high:
        needs.append(f"{len(na_high)} serious check(s) cannot be made from the drawings: " + ", ".join(f["title"] for f in na_high[:4]))
    for d in differences or []:
        needs.append(f"{d['label']}: application says {d['declared']}, drawings show {d['drawing']}")
    s = {
        "applicable_checks": len(findings),
        "pass": sum(f["result"] == "pass" for f in findings),
        "fail": len(fails),
        "not_assessable": sum(f["result"] == "not_assessable" for f in findings),
        "fail_by_severity": {k: sum(f["severity"] == k for f in fails) for k in ("high", "medium", "low")},
        "needs_information": needs,
        "differences": differences or [],
    }
    s["determined_pct"] = round(100 * (s["pass"] + s["fail"]) / max(1, s["applicable_checks"]), 1)
    if s["fail_by_severity"]["high"]:
        s["result_code"], s["recommendation"] = "not_recommended", "NOT RECOMMENDED — blocker deficiencies"
    elif needs:
        s["result_code"], s["recommendation"] = "needs_information", "NEEDS INFORMATION — key plans, evidence or building details missing"
    elif s["fail"] or s["not_assessable"]:
        s["result_code"], s["recommendation"] = "officer_review", "REQUIRES OFFICER REVIEW"
    else:
        s["result_code"], s["recommendation"] = "no_deficiency", "NO DEFICIENCY DETECTED IN DRAWINGS — proceed to inspection"
    s["decision_rule"] = ("A failed serious check precludes recommendation. Missing key drawings, unreadable evidence on a serious check, "
                          "or a difference between the application and the drawings gives 'Needs information' — never a clean pass. "
                          "'No deficiency detected' never means the building is certified safe; the designated officer decides after inspection.")
    return s


# ---------------- V2: plain-language transparency ----------------
WHEN = {
    "ACC-01": "buildings taller than 15 m", "ACC-02": "buildings taller than 15 m", "EGR-01": "buildings taller than 15 m",
    "EGR-02": "all buildings", "EGR-03": "all buildings", "EGR-04": "all buildings", "EGR-05": "buildings taller than 24 m",
    "SUP-01": "buildings taller than 15 m",
    "SUP-02": "non-residential buildings above 15 m, any building above 45 m, or any building with a basement",
    "SUP-03": "buildings above 15 m, hospitals, assembly halls and shops/malls",
    "SUP-04": "buildings above 15 m, factories, warehouses and hazardous storage",
    "SUP-05": "buildings taller than 15 m", "SUP-06": "buildings taller than 15 m", "SUP-07": "buildings taller than 15 m",
    "SUP-08": "buildings taller than 15 m", "SUP-09": "all buildings", "SUP-10": "all buildings",
}


def selection(ctx: dict) -> dict:
    """Which rules apply to this building and why the others were skipped."""
    applied, skipped = [], []
    for r in RULES:
        (applied if r["applies"](ctx) else skipped).append({"id": r["id"], "title": r["title"], "applies_to": WHEN.get(r["id"], "")})
    return {"applied": applied, "skipped": skipped}


def _num(s):
    import re
    m = re.search(r"-?\d[\d,]*\.?\d*", s or "")
    return float(m.group(0).replace(",", "")) if m else None


def _fmt(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.2f}".rstrip("0").rstrip(".")


def plain(f: dict) -> str:
    """One sentence any officer can read."""
    res, ev, rq = f.get("result"), f.get("extracted_value"), f.get("required_value") or ""
    if res == "pass":
        return f"Meets the requirement: the plan shows {ev}." if ev not in (None, "Yes") else "Meets the requirement: shown on the plan."
    if res == "not_assessable":
        return "The plan does not show this clearly enough to check. Ask the applicant for it, or verify it during the site inspection."
    if rq == "Required" or ev in ("No", None):
        return "Not shown on the plan, but this building needs it. The applicant must add it."
    a, b = _num(ev), _num(rq)
    if a is not None and b is not None:
        gap = abs(b - a)
        unit = (ev or "").split()[-1] if ev and len(ev.split()) > 1 else ""
        if rq.startswith("≥"):
            return f"The plan shows {ev}, but the rule needs at least {rq[2:]}. It is short by {_fmt(gap)} {unit}".rstrip() + "."
        if rq.startswith("≤"):
            return f"The plan shows {ev}, but the rule allows at most {rq[2:]}. It is over by {_fmt(gap)} {unit}".rstrip() + "."
    return f"The plan shows {ev}; the requirement is {rq}."
