from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from notifications.store import (
    NotificationType,
    create_notification,
    get_notifications,
    mark_read,
    mark_all_read,
    get_unread_count,
    _store,
)
from core.logging_middleware import logger

router = APIRouter(prefix="/notifications", tags=["Campus Notifications"])


# ── Request / Response schemas ────────────────────────────────────────────────

class NotificationOut(BaseModel):
    id: str
    student_id: str
    title: str
    message: str
    type: str
    is_read: bool
    created_at: str


class PaginatedNotifications(BaseModel):
    notifications: list[NotificationOut]
    pagination: dict


class SendNotificationRequest(BaseModel):
    student_id: str
    title: str
    message: str
    type: NotificationType


class BulkNotifyRequest(BaseModel):
    student_ids: list[str]
    title: str
    message: str
    type: NotificationType
    top_n: int | None = None   # for Stage 6 priority inbox seeding


class MarkReadResponse(BaseModel):
    id: str
    is_read: bool


class MarkAllReadResponse(BaseModel):
    updated_count: int


class UnreadCountResponse(BaseModel):
    student_id: str
    unread_count: int


class PriorityNotificationOut(BaseModel):
    id: str
    title: str
    message: str
    type: str
    is_read: bool
    created_at: str
    priority_score: float


# ── Stage 1 & 2: Core CRUD ────────────────────────────────────────────────────

@router.get(
    "/{student_id}",
    response_model=PaginatedNotifications,
    summary="Stage 1 – Fetch paginated notifications for a student",
)
def list_notifications(
    student_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    type: NotificationType | None = Query(None),
):
    logger.info(f"Fetching notifications for student={student_id} page={page} limit={limit} type={type}")
    items, total = get_notifications(student_id, page, limit, type)
    return PaginatedNotifications(
        notifications=[NotificationOut(**n) for n in items],
        pagination={"page": page, "limit": limit, "total": total},
    )


@router.post(
    "/",
    response_model=NotificationOut,
    status_code=201,
    summary="Stage 1 – Create & send a notification to a student",
)
def send_notification(body: SendNotificationRequest):
    logger.info(f"Creating notification for student={body.student_id} type={body.type}")
    notif = create_notification(body.student_id, body.title, body.message, body.type)
    return NotificationOut(**notif)


@router.patch(
    "/{student_id}/{notif_id}/read",
    response_model=MarkReadResponse,
    summary="Stage 1 – Mark a single notification as read",
)
def mark_one_read(student_id: str, notif_id: str):
    result = mark_read(student_id, notif_id)
    if not result:
        raise HTTPException(status_code=404, detail="Notification not found")
    logger.info(f"Marked read: notif={notif_id} student={student_id}")
    return MarkReadResponse(id=result["id"], is_read=result["is_read"])


@router.patch(
    "/{student_id}/read-all",
    response_model=MarkAllReadResponse,
    summary="Stage 1 – Mark ALL notifications as read for a student",
)
def mark_all(student_id: str):
    count = mark_all_read(student_id)
    logger.info(f"Marked all read: student={student_id} count={count}")
    return MarkAllReadResponse(updated_count=count)


# ── Stage 4: Unread count (avoids full list fetch on page load) ───────────────

@router.get(
    "/{student_id}/unread-count",
    response_model=UnreadCountResponse,
    summary="Stage 4 – Get unread notification count (lightweight, for badge on page load)",
)
def unread_count(student_id: str):
    """
    Performance optimisation: the frontend calls this on every page load
    instead of fetching the full notification list. This is O(n) over the
    student's notifications only, and can be cached in Redis with a short TTL.
    """
    count = get_unread_count(student_id)
    return UnreadCountResponse(student_id=student_id, unread_count=count)


# ── Stage 5: Bulk notify with error isolation ─────────────────────────────────

@router.post(
    "/bulk-notify",
    summary="Stage 5 – Send notifications to many students reliably",
    status_code=202,
)
def bulk_notify(body: BulkNotifyRequest):
    """
    Redesigned bulk notify:
    - Each student is processed independently (one failure doesn't affect others)
    - DB save happens first (source of truth)
    - Email/push would be enqueued per-student (simulated here with logging)
    - Returns summary of successes and failures
    """
    successes = []
    failures = []

    for student_id in body.student_ids:
        try:
            # Step 1: Save to DB (always, regardless of email/push outcome)
            notif = create_notification(student_id, body.title, body.message, body.type)

            # Step 2: Simulate email enqueue (in prod: enqueue to BullMQ/Celery)
            logger.info(f"[bulk] Enqueued email for student={student_id} notif={notif['id']}")

            # Step 3: Simulate push notification
            logger.info(f"[bulk] Enqueued push for student={student_id}")

            successes.append(student_id)

        except Exception as e:
            # Isolate failure — continue processing remaining students
            logger.error(f"[bulk] Failed for student={student_id}: {e}")
            failures.append({"student_id": student_id, "error": str(e)})

    logger.info(f"[bulk] Done: {len(successes)} success, {len(failures)} failed")
    return {
        "status": "completed",
        "total": len(body.student_ids),
        "succeeded": len(successes),
        "failed": len(failures),
        "failures": failures,
    }


# ── Stage 6: Priority Inbox ───────────────────────────────────────────────────

# Type weights: Placement > Result > Event
TYPE_WEIGHT = {
    "Placement": 3,
    "Result": 2,
    "Event": 1,
}

# Recency weight: notifications decay over time (half-life ~24 hours)
def _recency_score(created_at_iso: str) -> float:
    try:
        created = datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
        age_hours = (datetime.now(created.tzinfo) - created).total_seconds() / 3600
        # Exponential decay: score halves every 24 hours
        return 1.0 / (1.0 + age_hours / 24)
    except Exception:
        return 0.0


def _priority_score(notif: dict) -> float:
    type_w = TYPE_WEIGHT.get(notif["type"], 1)
    recency_w = _recency_score(notif["created_at"])
    # Combined score: type has more weight than recency
    return round(type_w * 0.7 + recency_w * 0.3, 4)


@router.get(
    "/{student_id}/priority-inbox",
    response_model=list[PriorityNotificationOut],
    summary="Stage 6 – Priority inbox: top-N unread notifications by type weight + recency",
)
def priority_inbox(
    student_id: str,
    top_n: int = Query(10, ge=1, le=100, description="Number of top notifications to return"),
):
    """
    Priority Inbox — Stage 6
    ========================
    Surfaces the top N most important unread notifications.

    Priority score = 0.7 * type_weight + 0.3 * recency_score
    - type_weight:   Placement=3, Result=2, Event=1
    - recency_score: exponential decay (halves every 24h)

    This ensures placement notifications always surface above events,
    and newer notifications rank above older ones of the same type.
    """
    all_notifs, _ = get_notifications(student_id, page=1, limit=10000)
    unread = [n for n in all_notifs if not n["is_read"]]

    scored = sorted(unread, key=_priority_score, reverse=True)[:top_n]

    logger.info(f"Priority inbox: student={student_id} top_n={top_n} unread={len(unread)}")

    return [
        PriorityNotificationOut(**n, priority_score=_priority_score(n))
        for n in scored
    ]


# ── Stage 3: Query for Placement notifications in last 7 days ────────────────

@router.get(
    "/recent-placements",
    summary="Stage 3 – Students who got a Placement notification in last 7 days",
)
def recent_placements():
    """
    Equivalent to the SQL query:
        SELECT DISTINCT student_id FROM notifications
        WHERE type = 'Placement' AND created_at >= NOW() - INTERVAL '7 days'

    In prod this runs against the PostgreSQL DB with index on (type, created_at).
    Here it runs against the in-memory store.
    """
    cutoff = datetime.utcnow() - timedelta(days=7)
    result = set()
    for student_id, notifs in _store.items():
        for n in notifs:
            created = datetime.fromisoformat(n["created_at"].replace("Z", ""))
            if n["type"] == "Placement" and created >= cutoff:
                result.add(student_id)
    return {"student_ids": list(result), "count": len(result)}