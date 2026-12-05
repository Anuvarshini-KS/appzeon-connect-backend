from fastapi import APIRouter, Depends

from app.access import load_task, require_task_visible
from app.database import get_db
from app.serialize import activity_out
from app.utils.security import get_current_user

router = APIRouter()


@router.get("", summary="List activity", operation_id="list_activity")
def list_activity(task_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    task = load_task(db, task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    rows = list(db.activity.find({"task_id": task["_id"]}).sort("created_at", -1))
    users = {row["_id"]: row for row in db.users.find({"_id": {"$in": [item.get("user_id") for item in rows if item.get("user_id")]}}, {"name": 1})}
    return [activity_out(row, users) for row in rows]
