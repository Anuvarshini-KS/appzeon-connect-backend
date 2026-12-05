import re
from datetime import date, datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException

ROLES = ("admin", "manager", "developer")
ASSIGNABLE_ROLES = ("manager", "developer")
PROJECT_STATUSES = ("planning", "active", "on_hold", "completed")
TASK_STATUSES = ("pending", "to_be_discussed", "on_hold", "in_progress", "in_review", "completed")
MANAGER_ONLY_STATUSES = ("to_be_discussed", "on_hold")
# Developers submit work for review; only admin/PM mark tasks completed.
DEVELOPER_BLOCKED_STATUSES = MANAGER_ONLY_STATUSES + ("completed",)
PRIORITIES = ("low", "medium", "high", "critical")


def now():
    return datetime.now(timezone.utc)


def today_str():
    return date.today().isoformat()


def iso(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def parse_object_id(value, label="id"):
    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail=f"Invalid {label}")


def clean_email(value: str) -> str:
    email = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address")
    return email


def clean_company_email(value: str) -> str:
    email = clean_email(value)
    if not email.endswith("@appzeon.dev"):
        raise ValueError("Only @appzeon.dev email addresses are allowed")
    return email


def parse_day(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except (TypeError, ValueError):
        raise ValueError("Use the date format YYYY-MM-DD")


def ensure_choice(value, allowed, label):
    if value not in allowed:
        raise HTTPException(status_code=400, detail=f"{label} must be one of: {', '.join(allowed)}")
    return value


def is_overdue(task) -> bool:
    due = task.get("due_date")
    if not due or task.get("status") == "completed":
        return False
    return due < today_str()


def paginated(total, page, limit, items):
    pages = max(1, (total + limit - 1) // limit) if total else 1
    return {"items": items, "total": total, "page": page, "pages": pages, "limit": limit}


def page_window(page: int, limit: int):
    page = max(page, 1)
    limit = min(max(limit, 1), 50)
    return page, limit, (page - 1) * limit
