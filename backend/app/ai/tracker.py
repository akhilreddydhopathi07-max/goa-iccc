"""V2: step-by-step tracking of every AI/ML run.

Each run is a list of stages. Each stage records: what it does in plain language, status, start/finish time,
duration, and the data captured at that step (shown to officers as "what the system found here").
Stages are committed as they change so the UI can show the live current step.
"""
from datetime import datetime

from ..models import AiRun


class Tracker:
    def __init__(self, db, module: str, kind: str, title: str, stages: list[tuple[str, str, str]],
                 entity: str | None = None, entity_id=None, user: str | None = None, model: str | None = None):
        self.db = db
        self.run = AiRun(module=module, kind=kind, title=title, entity=entity, entity_id=str(entity_id) if entity_id else None,
                         triggered_by=user, model=model, status="running",
                         stages=[{"key": k, "label": l, "plain": p, "status": "pending", "started_at": None,
                                  "finished_at": None, "duration_ms": None, "data": None, "note": None}
                                 for k, l, p in stages])
        db.add(self.run)
        db.flush()

    @property
    def id(self):
        return self.run.id

    def _set(self, key, **kw):
        st = [dict(s) for s in self.run.stages]
        for s in st:
            if s["key"] == key:
                s.update(kw)
        self.run.stages = st  # reassign so SQLAlchemy persists JSON
        self.db.commit()

    def _get(self, key):
        return next(s for s in self.run.stages if s["key"] == key)

    def start(self, key):
        self.run.current_stage = key
        self._set(key, status="running", started_at=datetime.utcnow().isoformat())

    def done(self, key, data: dict | None = None, note: str | None = None):
        s = self._get(key)
        now = datetime.utcnow()
        started = datetime.fromisoformat(s["started_at"]) if s["started_at"] else now
        self._set(key, status="done", started_at=started.isoformat(), finished_at=now.isoformat(),
                  duration_ms=int((now - started).total_seconds() * 1000), data=data, note=note)

    def step(self, key, data: dict | None = None, note: str | None = None):
        """Start and finish a quick stage in one call."""
        self.start(key)
        self.done(key, data, note)

    def skip(self, key, note: str):
        self._set(key, status="skipped", note=note)

    def fail(self, key, error: str):
        self._set(key, status="failed", note=error, finished_at=datetime.utcnow().isoformat())
        self.finish("failed", error=error)

    def finish(self, status: str = "done", summary: str | None = None, error: str | None = None, model: str | None = None):
        self.run.status, self.run.finished_at = status, datetime.utcnow()
        self.run.current_stage = None
        if summary:
            self.run.output_summary = summary
        if error:
            self.run.error = error
        if model:
            self.run.model = model
        self.db.commit()
