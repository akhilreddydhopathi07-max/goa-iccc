"""Data model for the Goa Agni Rakhonn platform (M1–M9). Shared IDs: station, employee, asset, incident, building/application."""
from datetime import datetime, date

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now():
    return datetime.utcnow()


# ---------------- M1 Platform core ----------------
class Zone(Base):
    __tablename__ = "zones"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    head_designation: Mapped[str] = mapped_column(String(80))
    stations: Mapped[list["Station"]] = relationship(back_populates="zone")


class Station(Base):
    __tablename__ = "stations"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    phone: Mapped[str | None] = mapped_column(String(32))
    is_hq: Mapped[bool] = mapped_column(Boolean, default=False)
    zone: Mapped[Zone] = relationship(back_populates="stations")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32))
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"))
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    language: Mapped[str] = mapped_column(String(8), default="en")
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret: Mapped[str | None] = mapped_column(String(64))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime)
    station: Mapped[Station | None] = relationship()


class AppMeta(Base):
    __tablename__ = "app_meta"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    username: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSON)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    level: Mapped[str] = mapped_column(String(16), default="info")  # info|warning|critical
    module: Mapped[str] = mapped_column(String(16), default="M1")
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    role: Mapped[str | None] = mapped_column(String(32))
    link: Mapped[str | None] = mapped_column(String(200))
    channels: Mapped[list | None] = mapped_column(JSON)
    read_by: Mapped[list | None] = mapped_column(JSON, default=list)


class Integration(Base):
    __tablename__ = "integrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    rfp_ref: Mapped[str] = mapped_column(String(32))
    module: Mapped[str] = mapped_column(String(8))
    direction: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(24), default="simulated")  # live|simulated|pending_access|error
    last_sync: Mapped[datetime | None] = mapped_column(DateTime)
    records_last_sync: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)


class IntegrationLog(Base):
    __tablename__ = "integration_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    integration_code: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(16))
    records: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)


class AiRun(Base):
    """V2 AI register: every AI/ML run with its steps, timings, data captured, model and outcome (transparency)."""
    __tablename__ = "ai_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    module: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(240))
    entity: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40))
    triggered_by: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|done|failed
    current_stage: Mapped[str | None] = mapped_column(String(40))
    stages: Mapped[list | None] = mapped_column(JSON)
    output_summary: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)


class BackupJob(Base):
    __tablename__ = "backup_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    kind: Mapped[str] = mapped_column(String(16))  # backup|restore_test
    status: Mapped[str] = mapped_column(String(16))
    size_mb: Mapped[float] = mapped_column(Float, default=0)
    tables: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text)


# ---------------- M2 Digitisation & DMS ----------------
class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    record_type: Mapped[str] = mapped_column(String(40))  # personnel|asset|maintenance|incident|inspection|procurement|other
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("migration_batches.id"))
    filename: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    ocr_text: Mapped[str | None] = mapped_column(Text)
    extracted: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded|extracted|verified|exception
    linked_entity: Mapped[str | None] = mapped_column(String(64))
    year: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    verified_by: Mapped[str | None] = mapped_column(String(64))
    ai_run_id: Mapped[int | None] = mapped_column(ForeignKey("ai_runs.id"))


class MigrationBatch(Base):
    __tablename__ = "migration_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    record_type: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(160))
    years: Mapped[str | None] = mapped_column(String(40))
    total: Mapped[int] = mapped_column(Integer, default=0)
    imported: Mapped[int] = mapped_column(Integer, default=0)
    exceptions: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned|scanning|verifying|reconciled|signed_off
    owner: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------- M3 Personnel ----------------
class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    emp_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    hrms_id: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(120))
    rank: Mapped[str] = mapped_column(String(60))
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    phone: Mapped[str | None] = mapped_column(String(20))
    join_date: Mapped[date | None] = mapped_column(Date)
    retirement_date: Mapped[date | None] = mapped_column(Date)
    qualifications: Mapped[list | None] = mapped_column(JSON)
    duty_status: Mapped[str] = mapped_column(String(20), default="off_duty")  # on_duty|off_duty|under_training|on_leave
    shift: Mapped[str | None] = mapped_column(String(8))  # A|B|C
    lifecycle: Mapped[str] = mapped_column(String(20), default="active")  # recruited|probation|active|transferred|retired
    performance: Mapped[dict | None] = mapped_column(JSON)
    service_history: Mapped[list | None] = mapped_column(JSON)
    hrms_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    station: Mapped[Station] = relationship()


class DutyEvent(Base):
    __tablename__ = "duty_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    status: Mapped[str] = mapped_column(String(20))
    by_user: Mapped[str | None] = mapped_column(String(64))


class Attendance(Base):
    __tablename__ = "attendance"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    check_in: Mapped[datetime | None] = mapped_column(DateTime)
    check_out: Mapped[datetime | None] = mapped_column(DateTime)
    method: Mapped[str] = mapped_column(String(16), default="web")


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(24))
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    approver: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    employee: Mapped[Employee] = relationship()


class TrainingRecord(Base):
    __tablename__ = "training_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    course: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))  # course|drill|certification
    held_on: Mapped[date] = mapped_column(Date)
    score: Mapped[float | None] = mapped_column(Float)
    passed: Mapped[bool] = mapped_column(Boolean, default=True)
    valid_until: Mapped[date | None] = mapped_column(Date)


# ---------------- M4 Assets ----------------
class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))  # vehicle|equipment
    category: Mapped[str] = mapped_column(String(60))
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    registration: Mapped[str | None] = mapped_column(String(24))
    make_model: Mapped[str | None] = mapped_column(String(80))
    year: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="available")  # available|in_use|maintenance
    odometer_km: Mapped[float] = mapped_column(Float, default=0)
    engine_hours: Mapped[float] = mapped_column(Float, default=0)
    last_service: Mapped[date | None] = mapped_column(Date)
    warranty_until: Mapped[date | None] = mapped_column(Date)
    purchase_cost: Mapped[float | None] = mapped_column(Float)
    # V2.1 (SME critical 1): an item of equipment can be carried on a vehicle, or held at a station, store or workshop.
    serial: Mapped[str | None] = mapped_column(String(40))
    location_type: Mapped[str] = mapped_column(String(16), default="station")  # vehicle|station|store|workshop
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), index=True)  # vehicle currently carrying the item
    home_vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))  # vehicle the item normally belongs to
    essential: Mapped[bool] = mapped_column(Boolean, default=False)
    station: Mapped[Station] = relationship()


class KitRequirement(Base):
    """Required carried equipment per appliance type (indicative list, to be confirmed by DFES stores)."""
    __tablename__ = "kit_requirements"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_category: Mapped[str] = mapped_column(String(60), index=True)
    item_category: Mapped[str] = mapped_column(String(60))
    qty: Mapped[int] = mapped_column(Integer, default=1)
    essential: Mapped[bool] = mapped_column(Boolean, default=True)


class AssetTransfer(Base):
    __tablename__ = "asset_transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    action: Mapped[str] = mapped_column(String(16))  # attach|remove|transfer|to_workshop|return
    from_label: Mapped[str] = mapped_column(String(160))
    to_label: Mapped[str] = mapped_column(String(160))
    from_vehicle_id: Mapped[int | None] = mapped_column(Integer)
    to_vehicle_id: Mapped[int | None] = mapped_column(Integer)
    from_station_id: Mapped[int | None] = mapped_column(Integer)
    to_station_id: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(240))
    by_user: Mapped[str] = mapped_column(String(64))


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16))  # preventive|breakdown|repair
    system: Mapped[str] = mapped_column(String(40))  # engine|pump|brakes|electrical|hydraulics|tyres|body
    description: Mapped[str] = mapped_column(Text)
    cost: Mapped[float] = mapped_column(Float, default=0)
    downtime_days: Mapped[float] = mapped_column(Float, default=0)
    odometer_km: Mapped[float | None] = mapped_column(Float)


class WorkOrder(Base):
    __tablename__ = "work_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|in_progress|closed
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual|ai|inspection|field
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    return_approved_by: Mapped[str | None] = mapped_column(String(64))
    asset: Mapped[Asset] = relationship()


class Inspection(Base):
    __tablename__ = "inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    inspector: Mapped[str] = mapped_column(String(120))
    result: Mapped[str] = mapped_column(String(12))  # pass|fail|advisory
    checklist: Mapped[dict | None] = mapped_column(JSON)
    notes: Mapped[str | None] = mapped_column(Text)
    next_due: Mapped[date | None] = mapped_column(Date)


class ProcurementRequest(Base):
    __tablename__ = "procurements"
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(32), unique=True)
    item: Mapped[str] = mapped_column(String(200))
    qty: Mapped[int] = mapped_column(Integer)
    est_cost: Mapped[float] = mapped_column(Float)
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    status: Mapped[str] = mapped_column(String(16), default="indent")  # indent|approved|ordered|delivered|received
    history: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AssetPrediction(Base):
    __tablename__ = "asset_predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    risk_30d: Mapped[float] = mapped_column(Float)
    level: Mapped[str] = mapped_column(String(12))
    likely_system: Mapped[str | None] = mapped_column(String(40))
    factors: Mapped[list | None] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(32))
    review_status: Mapped[str] = mapped_column(String(16), default="new")  # new|scheduled|dismissed
    reviewed_by: Mapped[str | None] = mapped_column(String(64))


# ---------------- M5 Incidents ----------------
class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    incident_type: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(12), default="medium")  # low|medium|high|critical
    level: Mapped[int] = mapped_column(Integer, default=1)  # GFS Level I–IV
    status: Mapped[str] = mapped_column(String(20), default="received", index=True)
    location: Mapped[str] = mapped_column(String(240))
    landmark: Mapped[str | None] = mapped_column(String(160))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    caller_name: Mapped[str | None] = mapped_column(String(120))
    caller_phone: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    persons_trapped: Mapped[int | None] = mapped_column(Integer)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime)  # first station acknowledgement
    enroute_at: Mapped[datetime | None] = mapped_column(DateTime)  # first appliance leaves the station (turnout end)
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime)
    controlled_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    cause: Mapped[str | None] = mapped_column(String(160))
    casualties: Mapped[int] = mapped_column(Integer, default=0)
    injuries: Mapped[int] = mapped_column(Integer, default=0)
    rescues: Mapped[int] = mapped_column(Integer, default=0)
    property_loss: Mapped[float] = mapped_column(Float, default=0)
    property_saved: Mapped[float] = mapped_column(Float, default=0)
    report_status: Mapped[str] = mapped_column(String(16), default="none")  # none|provisional|final|validated
    created_by: Mapped[str | None] = mapped_column(String(64))
    ref_112: Mapped[str | None] = mapped_column(String(40))  # ERSS-112 reference carried from the 112 call (sample)
    call_language: Mapped[str | None] = mapped_column(String(16))
    station: Mapped[Station] = relationship()


class CallRecord(Base):
    __tablename__ = "call_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    caller_phone: Mapped[str | None] = mapped_column(String(20))
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    audio: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    mime: Mapped[str | None] = mapped_column(String(60))
    duration_s: Mapped[float | None] = mapped_column(Float)
    transcript: Mapped[str | None] = mapped_column(Text)
    corrected_transcript: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(16))
    extracted: Mapped[dict | None] = mapped_column(JSON)
    ai_status: Mapped[str] = mapped_column(String(20), default="pending")
    ai_run_id: Mapped[int | None] = mapped_column(ForeignKey("ai_runs.id"))
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"))
    ref_112: Mapped[str | None] = mapped_column(String(40))
    language_hint: Mapped[str | None] = mapped_column(String(16))


class IncidentEvent(Base):
    __tablename__ = "incident_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    kind: Mapped[str] = mapped_column(String(16))  # status|comm|note|dispatch|media|escalation|system
    text: Mapped[str] = mapped_column(Text)
    channel: Mapped[str | None] = mapped_column(String(24))
    by_user: Mapped[str | None] = mapped_column(String(64))


class Deployment(Base):
    __tablename__ = "deployments"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    crew: Mapped[list | None] = mapped_column(JSON)
    dispatched_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime)
    enroute_at: Mapped[datetime | None] = mapped_column(DateTime)
    onscene_at: Mapped[datetime | None] = mapped_column(DateTime)
    released_at: Mapped[datetime | None] = mapped_column(DateTime)
    updates: Mapped[list | None] = mapped_column(JSON)  # [{status, ts, by, channel}] incl. radio updates during outages
    recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    asset: Mapped[Asset] = relationship()


class Media(Base):
    __tablename__ = "media"
    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # photo|video|drone|tv|aerial|document
    filename: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    caption: Mapped[str | None] = mapped_column(String(240))
    captured_at: Mapped[datetime | None] = mapped_column(DateTime)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    uploaded_by: Mapped[str | None] = mapped_column(String(64))


class Premises(Base):
    """Verified premises information for crew briefing (owner: Fire Prevention Wing / station)."""
    __tablename__ = "premises"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    address: Mapped[str] = mapped_column(String(240))
    keywords: Mapped[str] = mapped_column(String(240))
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    entrance: Mapped[str | None] = mapped_column(String(240))
    access: Mapped[str | None] = mapped_column(String(240))
    hazards: Mapped[list | None] = mapped_column(JSON)
    contact: Mapped[str | None] = mapped_column(String(120))
    noc_application_id: Mapped[int | None] = mapped_column(ForeignKey("noc_applications.id"))
    info_owner: Mapped[str] = mapped_column(String(120), default="Station Fire Officer (premises visit)")
    verified_on: Mapped[date | None] = mapped_column(Date)


class WaterPoint(Base):
    __tablename__ = "water_points"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(24))  # hydrant|static tank|well|river/creek
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    capacity: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16), default="working")
    owner: Mapped[str] = mapped_column(String(120), default="PWD Water Supply (to be agreed)")
    verified_on: Mapped[date | None] = mapped_column(Date)


# ---------------- M8 NOC ----------------
class NocApplication(Base):
    __tablename__ = "noc_applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    portal_ref: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    noc_type: Mapped[str] = mapped_column(String(16), default="initial")  # initial|final|renewal
    applicant: Mapped[str] = mapped_column(String(160))
    establishment_category: Mapped[str] = mapped_column(String(120))
    occupancy_class: Mapped[str] = mapped_column(String(8))
    building_name: Mapped[str] = mapped_column(String(160))
    address: Mapped[str] = mapped_column(String(240))
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    height_m: Mapped[float | None] = mapped_column(Float)
    floors: Mapped[int | None] = mapped_column(Integer)
    basements: Mapped[int | None] = mapped_column(Integer)
    plot_area_sqm: Mapped[float | None] = mapped_column(Float)
    built_up_sqm: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), default="received")
    priority: Mapped[str] = mapped_column(String(12), default="normal")
    assigned_to: Mapped[str | None] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    due_by: Mapped[date | None] = mapped_column(Date)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime)
    portal_note: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16), default="goa_online")  # goa_online|manual
    received_by: Mapped[str | None] = mapped_column(String(64))
    # V2.1 (SME critical 2): building-type verification with the original imported values retained
    mixed_uses: Mapped[list | None] = mapped_column(JSON)
    intake_reason: Mapped[str | None] = mapped_column(String(80))
    portal_link_ref: Mapped[str | None] = mapped_column(String(40))  # Goa Online number when a staff upload belongs to a portal application
    type_status: Mapped[str] = mapped_column(String(16), default="unverified")  # unverified|verified|corrected
    verified_by: Mapped[str | None] = mapped_column(String(64))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    original_values: Mapped[dict | None] = mapped_column(JSON)
    corrections: Mapped[list | None] = mapped_column(JSON)
    resolutions: Mapped[dict | None] = mapped_column(JSON)  # declared-vs-drawing differences resolved by the officer


class PlanFile(Base):
    __tablename__ = "plan_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("noc_applications.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    filename: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    pages: Mapped[int] = mapped_column(Integer, default=1)
    checksum: Mapped[str] = mapped_column(String(64))
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    uploaded_by: Mapped[str | None] = mapped_column(String(64))
    channel: Mapped[str | None] = mapped_column(String(24))  # goa_online|staff_upload
    note: Mapped[str | None] = mapped_column(String(240))


class NocAnalysis(Base):
    __tablename__ = "noc_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("noc_applications.id"), index=True)
    plan_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|done|failed
    stage: Mapped[str | None] = mapped_column(String(60))
    progress: Mapped[float] = mapped_column(Float, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    quality: Mapped[dict | None] = mapped_column(JSON)
    extracted: Mapped[dict | None] = mapped_column(JSON)
    summary: Mapped[dict | None] = mapped_column(JSON)
    ai_observations: Mapped[list | None] = mapped_column(JSON)
    model: Mapped[str | None] = mapped_column(String(160))
    rulepack_version: Mapped[str] = mapped_column(String(80))
    error: Mapped[str | None] = mapped_column(Text)
    ai_run_id: Mapped[int | None] = mapped_column(ForeignKey("ai_runs.id"))


class NocFinding(Base):
    __tablename__ = "noc_findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("noc_analyses.id"), index=True)
    rule_id: Mapped[str] = mapped_column(String(24))
    group: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(240))
    clause: Mapped[str] = mapped_column(String(160))
    severity: Mapped[str] = mapped_column(String(12))  # high|medium|low
    result: Mapped[str] = mapped_column(String(16))  # fail|pass|not_assessable
    extracted_value: Mapped[str | None] = mapped_column(String(80))
    required_value: Mapped[str | None] = mapped_column(String(80))
    evidence: Mapped[str | None] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float | None] = mapped_column(Float)
    correction: Mapped[str | None] = mapped_column(Text)
    officer_decision: Mapped[str | None] = mapped_column(String(16))  # accepted|rejected|clarify
    officer_remark: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None] = mapped_column(String(64))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    bbox: Mapped[list | None] = mapped_column(JSON)  # normalised [x0,y0,x1,y1] of the evidence on the sheet
    officer_result: Mapped[str | None] = mapped_column(String(16))  # officer-changed result (AI result kept in `result`)


# ---------------- M9 Prediction ----------------
class RiskRun(Base):
    __tablename__ = "risk_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    model_version: Mapped[str] = mapped_column(String(32))
    weather_source: Mapped[str] = mapped_column(String(60))
    metrics: Mapped[dict | None] = mapped_column(JSON)
    horizon_days: Mapped[int] = mapped_column(Integer, default=7)


class RiskScore(Base):
    __tablename__ = "risk_scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("risk_runs.id"), index=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    expected_incidents: Mapped[float] = mapped_column(Float)
    probability: Mapped[float] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float)
    level: Mapped[str] = mapped_column(String(12))
    weather: Mapped[dict | None] = mapped_column(JSON)
    factors: Mapped[list | None] = mapped_column(JSON)
    likely_type: Mapped[str | None] = mapped_column(String(40))


class EarlyWarning(Base):
    __tablename__ = "early_warnings"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    area: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(12))
    message: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date] = mapped_column(Date)
    channels: Mapped[list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft|approved|sent|cancelled
    approved_by: Mapped[str | None] = mapped_column(String(64))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    source_run_id: Mapped[int | None] = mapped_column(ForeignKey("risk_runs.id"))


class SocialSignal(Base):
    __tablename__ = "social_signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    source: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    area_guess: Mapped[str | None] = mapped_column(String(80))
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    sentiment: Mapped[float | None] = mapped_column(Float)
    fire_related: Mapped[bool] = mapped_column(Boolean, default=True)
    verification: Mapped[str] = mapped_column(String(16), default="unverified")  # unverified|verified|dismissed
