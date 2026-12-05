from fastapi import APIRouter, Depends, HTTPException

from app.access import load_task, require_task_visible
from app.database import get_db
from app.helpers import now
from app.mentions import create_mention_notifications
from app.schemas import CommentCreate
from app.serialize import comment_out
from app.utils.security import get_current_user

router = APIRouter()


@router.get("", summary="List comments", operation_id="list_comments")
def list_comments(task_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    task = load_task(db, task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    rows = list(db.comments.find({"task_id": task["_id"]}).sort("created_at", 1))
    users = {row["_id"]: row for row in db.users.find({"_id": {"$in": [item["user_id"] for item in rows]}}, {"name": 1})}
    return [comment_out(row, users) for row in rows]


@router.post("", status_code=201, summary="Create comment", operation_id="create_comment")
def create_comment(payload: CommentCreate, user=Depends(get_current_user), db=Depends(get_db)):
    task = load_task(db, payload.task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    document = {"task_id": task["_id"], "user_id": user["_id"], "content": payload.content, "created_at": now()}
    result = db.comments.insert_one(document)
    document["_id"] = result.inserted_id
    # Create notifications for @mentions (e.g. "@Sara please check this")
    create_mention_notifications(db, document, user, task)
    return comment_out(document, {user["_id"]: user})


@router.delete("/{comment_id}", status_code=204, summary="Delete comment", operation_id="delete_comment")
def delete_comment(comment_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    from app.helpers import parse_object_id

    comment = db.comments.find_one({"_id": parse_object_id(comment_id, "comment id")})
    if comment is None:
        raise HTTPException(status_code=404, detail="Comment not found")
    task = load_task(db, str(comment["task_id"]))
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    if comment["user_id"] != user["_id"] and user["role"] not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="You can only delete your own comments")
    db.comments.delete_one({"_id": comment["_id"]})

