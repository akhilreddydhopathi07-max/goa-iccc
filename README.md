# Goa ICCC — Goa Fire & Emergency Services

Integrated digital platform for Goa Fire & Emergency Services (DFES), built against the amended JV RFP
("Digital Infrastructure Development, Automation & Computerization, Software Development, Online Fire NOC System,
and AI-based Fire Incident Prediction System"). This is a demonstration build with **synthetic data**.

## Modules

| Module | What it does | RFP |
| --- | --- | --- |
| M1 Platform Core & Governance | JWT sign-in, TOTP MFA, 10 roles with station scoping, 4 languages, integration hub, audit trail, notifications, SLA monitor, backup/restore tests | 2.1.1, 2.1.2, 2.2, 2.3 |
| M2 Digitisation & DMS | Migration batches, scan upload, GPT vision OCR/field extraction, verification workbench, full-text search, checksums | 2.1.1 |
| M3 Personnel | HRMS sync (simulated), duty board, duty status, attendance, leave workflow, training and certification | 2.1.1 |
| M4 Assets & Predictive Maintenance | 73-appliance fleet + equipment, status engine, dispatch blocking, work orders, inspections, procurement, heat map, gradient-boosting breakdown-risk model | 2.1.1 |
| M5 Incidents & AI Call Logger | Record/upload call → OpenAI speech-to-text → GPT extraction → operator confirms; dispatch with nearest-resource ranking, Level I–IV escalation, timeline, comms log, media, reports | 2.1.2 |
| M6 Field Mobile App | Phone-first crew app: dispatch acknowledgement, status, photos, field notes, duty, appliance checks, leave | 2.1.1, 2.1.2 |
| M7 Command Dashboard | Live map (readiness / risk layers), active incidents, KPIs (response, control, casualty-free), station comparison, monthly trends | 2.1.1, 2.1.2 |
| M8 AI Fire NOC | Goa Online connector (simulated), plan viewer, 7-stage AI pipeline (GPT vision, text-layer fallback), Goa rule-pack, finding-level officer review, return to portal, revision diff | 2.1.3 |
| M9 Fire Risk Prediction | Poisson gradient boosting per station-day (weather, dry spell, season, festivals, recent activity), 7-day forecast, GIS map, building risk, early-warning approval workflow, social signals | 2.1.4 |

## Stack

React 19 + Vite + TypeScript + Tailwind (light GFS theme) · FastAPI · SQLAlchemy 2 · PostgreSQL ·
scikit-learn · PyMuPDF · OpenAI (GPT-5.4 vision + extraction, gpt-4o-transcribe speech-to-text) · Leaflet/OSM · Recharts.

## Run locally

```bash
# Postgres running locally, then:
cd backend && pip install -r requirements.txt
DATABASE_URL=postgresql://postgres@localhost/goaiccc uvicorn app.main:app --reload   # seeds + trains on first start
cd ../frontend && npm ci && npm run dev    # http://localhost:5173 (proxies /api)
```

Demo accounts (when `DEMO_MODE=true`): `director`, `admin`, `do.north`, `sfo.panaji`, `operator.hq`, `hr`, `stores`,
`noc.officer`, `analyst`, `crew.panaji` … password `Goa@2026`.

## Deploy on Railway

One service built from the `Dockerfile` (frontend served by FastAPI) + a Railway PostgreSQL database.

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` |
| `JWT_SECRET` | long random string |
| `DEMO_MODE` | `true` (seeds synthetic Goa data on first start) |
| `OPENAI_API_KEY` | enables all AI: NOC plan vision, document OCR, call extraction, speech-to-text |
| `OPENAI_MODEL` | optional, default `gpt-5.4` (vision) |
| `OPENAI_FAST_MODEL` | optional, default `gpt-5.4-mini` (call extraction) |
| `STT_MODEL` | optional, default `gpt-4o-transcribe` |

Health check: `/api/status` (reports seeding/training progress; ready in ~1–2 minutes on first boot).

## Honest boundaries

- All people, incidents, plans and records are synthetic. HRMS, Goa Online, IMD, telephony, SMS and SDC connectors are simulated and labelled as such.
- Weather: Open-Meteo is the interim provider until IMD API access; falls back to a labelled Goa climatology model.
- The NOC rule-pack values are indicative (NBC 2016 Part 4 structure) and must be replaced by the GFS-approved rule-pack.
- AI assists; officers decide. No module certifies a building, dispatches a crew or issues a public warning on its own.
- UI translations (Konkani, Marathi, Hindi) need review by GFS language officers.
