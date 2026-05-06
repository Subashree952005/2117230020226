from enum import Enum
from datetime import datetime
from pydantic import BaseModel
import uuid


class NotificationType(str, Enum):
    Event = "Event"
    Result = "Result"
    Placement = "Placement"


# ── In-memory store (replace with DB in production) ───────────────────────────
# Structure: { student_id: [ NotificationRecord, ... ] }
_store: dict[str, list[dict]] = {}


def _new_id() -> str:
    return str(uuid.uuid4())


def create_notification(student_id: str, title: str, message: str, ntype: NotificationType) -> dict:
    notif = {
        "id": _new_id(),
        "student_id": student_id,
        "title": title,
        "message": message,
        "type": ntype.value,
        "is_read": False,
        "created_at": datetime.utcnow().isoformat() + "Z",
    }
    _store.setdefault(student_id, []).append(notif)
    return notif


def get_notifications(
    student_id: str,
    page: int = 1,
    limit: int = 20,
    ntype: NotificationType | None = None,
) -> tuple[list[dict], int]:
    items = _store.get(student_id, [])
    if ntype:
        items = [n for n in items if n["type"] == ntype.value]
    items = sorted(items, key=lambda x: x["created_at"], reverse=True)
    total = len(items)
    start = (page - 1) * limit
    return items[start : start + limit], total


def mark_read(student_id: str, notif_id: str) -> dict | None:
    for n in _store.get(student_id, []):
        if n["id"] == notif_id:
            n["is_read"] = True
            return n
    return None


def mark_all_read(student_id: str) -> int:
    count = 0
    for n in _store.get(student_id, []):
        if not n["is_read"]:
            n["is_read"] = True
            count += 1
    return count


def get_unread_count(student_id: str) -> int:
    return sum(1 for n in _store.get(student_id, []) if not n["is_read"])