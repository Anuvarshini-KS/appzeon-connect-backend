from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query

from app.access import load_project, project_scope, require_project_visible, task_scope
from app.database import get_db
from app.helpers import TASK_STATUSES, today_str
from app.serialize import task_out
from app.utils.security import get_current_user

router = APIRouter()


def week_buckets():
    from datetime import date

    start = date.fromisoformat(today_str()) - timedelta(days=6)
    days = [start + timedelta(days=offset) for offset in range(7)]
    return days, [day.strftime("%a") for day in days]


def scoped_tasks(user, db, project_id=None):
    scope = task_scope(user, db)
    if not project_id:
        return scope, None
    project = load_project(db, project_id)
    require_project_visible(user, project)
    oid = project["_id"]
    if user["role"] == "admin":
        return {"project_id": oid}, project
    if user["role"] == "manager":
        return {"project_id": oid}, project
    return {"$and": [{"project_id": oid}, {"$or": [{"assignee_id": user["_id"]}, {"assignee_ids": user["_id"]}]}]}, project


@router.get("", summary="Get dashboard", operation_id="get_dashboard")
def get_dashboard(project_id: str | None = Query(default=None), user=Depends(get_current_user), db=Depends(get_db)):
    scope, project = scoped_tasks(user, db, project_id)
    grouped = {row["_id"]: row["count"] for row in db.tasks.aggregate([{"$match": scope}, {"$group": {"_id": "$status", "count": {"$sum": 1}}}])}
    by_status = {key: grouped.get(key, 0) for key in TASK_STATUSES}
    total = sum(by_status.values())
    overdue = db.tasks.count_documents({**scope, "status": {"$ne": "completed"}, "due_date": {"$lt": today_str(), "$nin": [None, ""]}})
    days, labels = week_buckets()
    day_keys = [day.isoformat() for day in days]
    created = {key: 0 for key in day_keys}
    completed = {key: 0 for key in day_keys}
    window_start = datetime.combine(days[0], time.min, tzinfo=timezone.utc)
    for task in db.tasks.find(
        {**scope, "$or": [{"created_at": {"$gte": window_start}}, {"status": "completed", "updated_at": {"$gte": window_start}}]},
        {"created_at": 1, "updated_at": 1, "status": 1},
    ):
        created_at = task.get("created_at")
        if created_at is not None and created_at.date().isoformat() in created:
            created[created_at.date().isoformat()] += 1
        if task.get("status") == "completed" and task.get("updated_at") and task["updated_at"].date().isoformat() in completed:
            completed[task["updated_at"].date().isoformat()] += 1
    created_this_week = sum(created.values())
    completed_this_week = sum(completed.values())
    workload = []
    for row in db.tasks.aggregate(
        [
            {"$match": scope},
            {"$group": {"_id": "$assignee_id", "total": {"$sum": 1}, "completed": {"$sum": {"$cond": [{"$eq": ["$status", "completed"]}, 1, 0]}}}},
            {"$sort": {"total": -1}},
            {"$limit": 6},
        ]
    ):
        person = db.users.find_one({"_id": row["_id"]}, {"name": 1}) if row["_id"] else None
        workload.append(
            {
                "id": str(row["_id"]) if row["_id"] else None,
                "name": person["name"] if person else "Unassigned",
                "total": row["total"],
                "completed": row["completed"],
            }
        )
    recent = list(db.tasks.find(scope).sort("updated_at", -1).limit(7))
    user_ids = [task.get("assignee_id") for task in recent]
    project_ids = [task.get("project_id") for task in recent]
    users = {row["_id"]: row for row in db.users.find({"_id": {"$in": [item for item in user_ids if item]}}, {"name": 1})}
    projects = {row["_id"]: row for row in db.projects.find({"_id": {"$in": [item for item in project_ids if item]}}, {"name": 1})}
    project_count = 1 if project else db.projects.count_documents(project_scope(user))
    return {
        "role": user["role"],
        "project_id": str(project["_id"]) if project else None,
        "project_name": project.get("name") if project else None,
        "projects": project_count,
        "tasks": total,
        "pending": by_status["pending"],
        "to_be_discussed": by_status["to_be_discussed"],
        "on_hold": by_status["on_hold"],
        "in_progress": by_status["in_progress"],
        "in_review": by_status["in_review"],
        "completed": by_status["completed"],
        "overdue": overdue,
        "completion_rate": round((by_status["completed"] / total) * 100) if total else 0,
        "created_this_week": created_this_week,
        "completed_this_week": completed_this_week,
        "by_status": by_status,
        "weekly": {"labels": labels, "created": [created[key] for key in day_keys], "completed": [completed[key] for key in day_keys]},
        "workload": workload,
        "recent_tasks": [task_out(task, projects, users) for task in recent],
        "week_start": days[0].isoformat(),
    }
