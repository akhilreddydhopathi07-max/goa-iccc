import hashlib
import math
from datetime import date, datetime

from sqlalchemy import inspect


def ser(obj, exclude=("content", "audio", "password_hash", "mfa_secret")) -> dict:
    if obj is None:
        return None
    out = {}
    for c in inspect(obj).mapper.column_attrs:
        if c.key in exclude:
            continue
        if c.key in inspect(obj).unloaded:
            continue
        v = getattr(obj, c.key)
        if isinstance(v, (datetime, date)):
            v = v.isoformat()
        out[c.key] = v
    return out


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def km(lat1, lon1, lat2, lon2) -> float:
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def page(q, page: int = 1, size: int = 50):
    total = q.count()
    items = q.offset((max(1, page) - 1) * size).limit(size).all()
    return total, items
