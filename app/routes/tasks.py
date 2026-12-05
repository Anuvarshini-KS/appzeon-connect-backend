import re

from fastapi import APIRouter, Depends, HTTPException

from app.access import (
    assignee_on_project,
    can_manage_tasks,
    load_project,
    load_task,
    require_task_visible,
    resolve_assignees,
    task_scope,
    validate_dates,
    validate_task_choices,
)
from app.database import get_db
from app.checklist import parse_checklist, toggle_checklist_item
from app.helpers import DEVELOPER_BLOCKED_STATUSES, MANAGER_ONLY_STATUSES, now, page_window, paginated, today_str
from app.mentions import create_assignment_notifications, create_status_change_notification
from app.schemas import ChecklistToggle, TaskUpdate, TaskWrite
from app.serialize import task_out
from app.utils.security import get_current_user

router = APIRouter()

STATUS_LABELS = {
    "pending": "To Do",
    "to_be_discussed": "To Be Discussed",
    "on_hold": "On Hold",
    "in_progress": "In Progress",
    "in_review": "In Review",
    "completed": "Completed",
}


def names_for(db, tasks):
    user_ids = []
    for task in tasks:
        if task.get("assignee_id"):
            user_ids.append(task["assignee_id"])
        user_ids.extend(task.get("assignee_ids") or [])
    project_ids = [task.get("project_id") for task in tasks]
    users = {row["_id"]: row for row in db.users.find({"_id": {"$in": [item for item in user_ids if item]}}, {"name": 1})}
    projects = {row["_id"]: row for row in db.projects.find({"_id": {"$in": [item for item in project_ids if item]}}, {"name": 1, "manager_id": 1, "developer_ids": 1})}
    return users, projects


def present(db, tasks):
    users, projects = names_for(db, tasks)
    return [task_out(task, projects, users) for task in tasks]


def record(db, task_id, user_id, action, detail):
    db.activity.insert_one(
        {"task_id": task_id, "user_id": user_id, "action": action, "detail": detail, "created_at": now()}
    )


@router.get("", summary="List tasks", operation_id="list_tasks")
def list_tasks(
    page: int = 1,
    limit: int = 10,
    search: str = "",
    status: str = "",
    priority: str = "",
    project_id: str = "",
    assignee_id: str = "",
    overdue: bool = False,
    mine: bool = False,
    sort: str = "due_date",
    order: str = "asc",
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    page, limit, skip = page_window(page, limit)
    query = dict(task_scope(user, db))
    if mine:
        query["$or"] = [{"assignee_id": user["_id"]}, {"assignee_ids": user["_id"]}]
    elif user["role"] == "developer" and assignee_id and assignee_id != str(user["_id"]):
        raise HTTPException(status_code=403, detail="You can only view your own tasks")
    if status:
        query["status"] = validate_task_choices(status, "medium")[0]
    if priority:
        query["priority"] = validate_task_choices("pending", priority)[1]
    if project_id:
        project = load_project(db, project_id)
        if user["role"] == "manager" and project.get("manager_id") != user["_id"]:
            raise HTTPException(status_code=404, detail="Project not found")
        if user["role"] == "developer" and user["_id"] not in (project.get("developer_ids") or []):
            raise HTTPException(status_code=404, detail="Project not found")
        query["project_id"] = project["_id"]
    if assignee_id and user["role"] != "developer":
        from app.helpers import parse_object_id

        query["assignee_id"] = parse_object_id(assignee_id, "assignee id")
    if search.strip():
        query["title"] = {"$regex": re.escape(search.strip()), "$options": "i"}
    if overdue:
        if query.get("status") == "completed":
            return paginated(0, page, limit, [])
        query["due_date"] = {"$lt": today_str(), "$nin": [None, ""]}
        query.setdefault("status", {"$ne": "completed"})
    total = db.tasks.count_documents(query)
    direction = 1 if order == "asc" else -1
    field = "due_date" if sort == "due_date" else "updated_at"
    rows = list(db.tasks.find(query).sort(field, direction).skip(skip).limit(limit))
    return paginated(total, page, limit, present(db, rows))


@router.post("", status_code=201, summary="Create task", operation_id="create_task")
def create_task(payload: TaskWrite, user=Depends(get_current_user), db=Depends(get_db)):
    project = load_project(db, payload.project_id)
    if not can_manage_tasks(user, project):
        raise HTTPException(status_code=403, detail="You do not have permission for this action")
    status, priority = validate_task_choices(payload.status, payload.priority)
    start_date, due_date = validate_dates(payload.start_date, payload.due_date, "Start date", "Due date")
    primary_id, assignee_ids = resolve_assignees(project, payload.assignee_ids, payload.assignee_id, actor=user)
    people = list(db.users.find({"_id": {"$in": assignee_ids}}, {"name": 1}))
    names = ", ".join(person["name"] for person in people) or "a teammate"
    description = payload.description.strip()
    document = {
        "title": payload.title,
        "description": description,
        "checklist": parse_checklist(description),
        "project_id": project["_id"],
        "assignee_id": primary_id,
        "assignee_ids": assignee_ids,
        "priority": priority,
        "status": status,
        "start_date": start_date,
        "due_date": due_date,
        "created_at": now(),
        "updated_at": now(),
    }
    result = db.tasks.insert_one(document)
    document["_id"] = result.inserted_id
    record(db, document["_id"], user["_id"], "created", f"Task created and assigned to {names}")
    create_assignment_notifications(db, document, user, assignee_ids)
    return present(db, [document])[0]


@router.get("/{task_id}", summary="Get task", operation_id="get_task")
def get_task(task_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    task = load_task(db, task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    if not task.get("checklist") and task.get("description"):
        checklist = parse_checklist(task.get("description") or "")
        if checklist:
            db.tasks.update_one({"_id": task["_id"]}, {"$set": {"checklist": checklist}})
            task["checklist"] = checklist
    return present(db, [task])[0]


@router.patch("/{task_id}", summary="Update / save task", operation_id="update_task")
def update_task(task_id: str, payload: TaskUpdate, user=Depends(get_current_user), db=Depends(get_db)):
    if not payload.model_fields_set:
        raise HTTPException(status_code=400, detail="Nothing to update")
    task = load_task(db, task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    if user["role"] == "developer":
        if payload.model_fields_set != {"status"}:
            raise HTTPException(status_code=403, detail="Developers can only update the status of assigned tasks")
        if payload.status in DEVELOPER_BLOCKED_STATUSES:
            raise HTTPException(
                status_code=403,
                detail="Developers can submit tasks for review (In Review). Only admins and project managers can complete or hold tasks.",
            )
    elif not can_manage_tasks(user, project or {}):
        raise HTTPException(status_code=403, detail="You do not have permission for this action")

    changes = {}
    next_project = project
    if "project_id" in payload.model_fields_set and payload.project_id:
        next_project = load_project(db, payload.project_id)
        if not can_manage_tasks(user, next_project):
            raise HTTPException(status_code=403, detail="You do not have permission for this action")
        changes["project_id"] = next_project["_id"]
    if "title" in payload.model_fields_set:
        title = (payload.title or "").strip()
        if len(title) < 2:
            raise HTTPException(status_code=400, detail="Title must be at least 2 characters")
        changes["title"] = title
    if "description" in payload.model_fields_set:
        description = (payload.description or "").strip()
        changes["description"] = description
        changes["checklist"] = parse_checklist(description, task.get("checklist"))
    if "priority" in payload.model_fields_set:
        changes["priority"] = validate_task_choices(task["status"], payload.priority)[1]
    if "status" in payload.model_fields_set:
        changes["status"] = validate_task_choices(payload.status, task["priority"])[0]
    if "assignee_ids" in payload.model_fields_set or ("assignee_id" in payload.model_fields_set and payload.assignee_id):
        primary_id, assignee_ids = resolve_assignees(next_project, payload.assignee_ids, payload.assignee_id, actor=user)
        changes["assignee_id"] = primary_id
        changes["assignee_ids"] = assignee_ids
    start_date = payload.start_date or task.get("start_date")
    due_date = payload.due_date or task.get("due_date")
    if "start_date" in payload.model_fields_set or "due_date" in payload.model_fields_set:
        start_date, due_date = validate_dates(start_date, due_date, "Start date", "Due date")
        changes["start_date"] = start_date
        changes["due_date"] = due_date
    if "project_id" in changes and "assignee_ids" not in changes:
        current_ids = task.get("assignee_ids") or ([task["assignee_id"]] if task.get("assignee_id") else [])
        primary_id, assignee_ids = resolve_assignees(next_project, [str(item) for item in current_ids], None, actor=user)
        changes["assignee_id"] = primary_id
        changes["assignee_ids"] = assignee_ids
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    changes["updated_at"] = now()
    db.tasks.update_one({"_id": task["_id"]}, {"$set": changes})
    if "status" in changes and changes["status"] != task.get("status"):
        old_status = task.get("status")
        new_status = changes["status"]
        record(
            db,
            task["_id"],
            user["_id"],
            "status_changed",
            f"{STATUS_LABELS.get(old_status, old_status)} → {STATUS_LABELS.get(new_status, new_status)}",
        )
        create_status_change_notification(db, {**task, **changes}, next_project, user, old_status, new_status)
    if "assignee_ids" in changes:
        people = list(db.users.find({"_id": {"$in": changes["assignee_ids"]}}, {"name": 1}))
        names = ", ".join(person["name"] for person in people) or "another teammate"
        record(db, task["_id"], user["_id"], "assignment_changed", f"Assigned to {names}")
        previous_ids = task.get("assignee_ids") or ([task["assignee_id"]] if task.get("assignee_id") else [])
        create_assignment_notifications(
            db,
            {**task, **changes},
            user,
            changes["assignee_ids"],
            previous_ids=previous_ids,
        )
    return present(db, [load_task(db, task_id)])[0]


@router.patch("/{task_id}/checklist/{item_id}", summary="Update checklist item", operation_id="update_checklist_item")
def update_checklist_item(
    task_id: str,
    item_id: str,
    payload: ChecklistToggle,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    task = load_task(db, task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    require_task_visible(user, task, project)
    next_items, found = toggle_checklist_item(task.get("checklist"), item_id, payload.done)
    if not found:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    db.tasks.update_one({"_id": task["_id"]}, {"$set": {"checklist": next_items, "updated_at": now()}})
    item = next(row for row in next_items if row["id"] == item_id)
    state = "done" if item["done"] else "open"
    record(db, task["_id"], user["_id"], "checklist_updated", f"Marked checklist item {state}: {item['text']}")
    return present(db, [load_task(db, task_id)])[0]


@router.delete("/{task_id}", status_code=204, summary="Delete task", operation_id="delete_task")
def delete_task(task_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    task = load_task(db, task_id)
    project = db.projects.find_one({"_id": task.get("project_id")})
    if not can_manage_tasks(user, project or {}):
        raise HTTPException(status_code=404, detail="Task not found")
    db.comments.delete_many({"task_id": task["_id"]})
    db.activity.delete_many({"task_id": task["_id"]})
    db.notifications.delete_many({"task_id": task["_id"]})
    db.tasks.delete_one({"_id": task["_id"]})

