"""Extract structured incident details from an emergency-call transcript (RFP I01)."""
import re

from .llm import AIUnavailable, ai_enabled, complete_json

INCIDENT_TYPES = ["Building fire", "Residential fire", "Commercial fire", "Industrial fire", "Vehicle fire",
                  "Grass / bush fire", "Forest fire", "LPG / gas leak", "Electrical fire", "Road accident rescue",
                  "Water rescue", "Building collapse", "Tree fall", "Animal rescue", "Hazmat / chemical",
                  "Landslide", "Other emergency"]

SYSTEM = (
    "You assist a Goa Fire & Emergency Services control-room operator. You read an emergency call transcript "
    "(it may mix English, Konkani, Marathi and Hindi) and extract details. Never invent facts: use null when "
    "the caller did not say it. Reply with JSON only."
)

PROMPT = """Transcript:
---
{t}
---
Goa fire stations: {stations}.
Station areas (indicative): Pilerne covers Calangute, Candolim, Saligao, Baga; Vasco covers Chicalim, Baina, Sada, Mormugao;
Margao covers Aquem, Fatorda, Navelim; Panaji covers Miramar, Caranzalem, Altinho, Patto; Porvorim covers Alto Porvorim, Sangolda;
Mapusa covers Mapusa market, Guirim, Duler; Verna covers Verna industrial estate.
Return JSON with keys:
incident_type (one of {types}), severity (low|medium|high|critical), location (as spoken, cleaned),
landmark, nearest_station (one of the station names or null), persons_trapped (int or null),
injuries_reported (int or null), caller_name, hazards (list of strings), summary (one sentence, English),
missing_details (list of what the operator should still ask, in English), confidence (0-1),
language (the caller's language: en|kok|mr|hi|mixed), translation_en (faithful English translation of the whole
transcript if it is not in English, else null),
evidence (object: for each of incident_type, severity, location, landmark, persons_trapped, caller_name that you filled,
the exact words from the transcript that support it, copied verbatim in the original language and script).
Write location, landmark and summary in English (transliterate place names)."""


def extract(transcript: str, station_names: list[str]) -> dict:
    if ai_enabled():
        try:
            data, model = complete_json(SYSTEM, PROMPT.format(t=transcript, stations=", ".join(station_names),
                                                              types=", ".join(INCIDENT_TYPES)), max_tokens=1200, fast=True)
            data["engine"] = model
            return data
        except AIUnavailable:
            pass
    return rule_based(transcript, station_names)


def rule_based(t: str, station_names: list[str]) -> dict:
    """Keyword fallback so intake never blocks when AI is unavailable."""
    low = t.lower()
    kw = [("gas", "LPG / gas leak"), ("cylinder", "LPG / gas leak"), ("accident", "Road accident rescue"),
          ("drown", "Water rescue"), ("river", "Water rescue"), ("collapse", "Building collapse"),
          ("tree", "Tree fall"), ("forest", "Forest fire"), ("grass", "Grass / bush fire"), ("bush", "Grass / bush fire"),
          ("car", "Vehicle fire"), ("bus", "Vehicle fire"), ("factory", "Industrial fire"), ("shop", "Commercial fire"),
          ("house", "Residential fire"), ("flat", "Residential fire"), ("building", "Building fire"), ("fire", "Building fire")]
    itype = next((v for k, v in kw if k in low), "Other emergency")
    station = next((s for s in station_names if s.lower() in low), None)
    trapped = None
    m = re.search(r"(\d+)\s+(people|persons|person|log|lok)\s+(trapped|stuck|inside|adkal)", low)
    if m:
        trapped = int(m.group(1))
    sev = "high" if any(w in low for w in ("trapped", "explosion", "spreading", "big fire", "many")) else "medium"
    return {"incident_type": itype, "severity": sev, "location": None, "landmark": None, "nearest_station": station,
            "persons_trapped": trapped, "injuries_reported": None, "caller_name": None, "hazards": [],
            "summary": t[:160], "missing_details": ["Exact address", "Landmark", "Persons trapped"],
            "confidence": 0.35, "engine": "rule-based fallback (AI key not configured)"}
