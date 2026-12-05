import re

from fastapi import APIRouter, Depends, HTTPException

from app.access import (
    load_project,
    project_scope,
    require_project_visible,
    validate_dates,
    validate_members,
    validate_project_status,
)
from app.database import get_db
from app.helpers import now, page_window, paginated
from app.schemas import ProjectUpdate, ProjectWrite
from app.serialize import project_out
from app.utils.permissions import require_roles
from app.utils.security import get_current_user

router = APIRouter()


def user_map(db, ids):
    clean = [item for item in ids if item is not None]
    if not clean:
        return {}
    return {row["_id"]: row for row in db.users.find({"_id": {"$in": clean}}, {"password_hash": 0})}


def task_counts(db, project_ids):
    counts = {project_id: {"total": 0, "completed": 0} for project_id in project_ids}
    if not project_ids:
        return counts
    for row in db.tasks.aggregate(
        [
            {"$match": {"project_id": {"$in": project_ids}}},
            {"$group": {"_id": {"project": "$project_id", "status": "$status"}, "count": {"$sum": 1}}},
        ]
    ):
        bucket = counts[row["_id"]["project"]]
        bucket["total"] += row["count"]
        if row["_id"]["status"] == "completed":
            bucket["completed"] += row["count"]
    return counts


def present(db, projects):
    ids = []
    for project in projects:
        ids.append(project.get("manager_id"))
        ids.extend(project.get("developer_ids") or [])
    users = user_map(db, ids)
    counts = task_counts(db, [project["_id"] for project in projects])
    return [project_out(project, users, counts) for project in projects]


@router.get("", summary="List projects", operation_id="list_projects")
def list_projects(
    page: int = 1,
    limit: int = 10,
    search: str = "",
    status: str = "",
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    page, limit, skip = page_window(page, limit)
    query = dict(project_scope(user))
    if status:
        query["status"] = validate_project_status(status)
    if search.strip():
        query["name"] = {"$regex": re.escape(search.strip()), "$options": "i"}
    total = db.projects.count_documents(query)
    rows = list(db.projects.find(query).sort("updated_at", -1).skip(skip).limit(limit))
    return paginated(total, page, limit, present(db, rows))


@router.post("", status_code=201, summary="Create project", operation_id="create_project")
def create_project(payload: ProjectWrite, _admin=Depends(require_roles("admin")), db=Depends(get_db)):
    validate_project_status(payload.status)
    start_date, end_date = validate_dates(payload.start_date, payload.end_date)
    manager_id, developer_ids = validate_members(db, payload.manager_id, payload.developer_ids)
    document = {
        "name": payload.name,
        "description": payload.description.strip(),
        "status": payload.status,
        "manager_id": manager_id,
        "developer_ids": developer_ids,
        "start_date": start_date,
        "end_date": end_date,
        "created_at": now(),
        "updated_at": now(),
    }
    result = db.projects.insert_one(document)
    document["_id"] = result.inserted_id
    return present(db, [document])[0]


@router.get("/{project_id}", summary="Get project", operation_id="get_project")
def get_project(project_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    project = load_project(db, project_id)
    require_project_visible(user, project)
    return present(db, [project])[0]


@router.patch("/{project_id}", summary="Update / save project", operation_id="update_project")
def update_project(project_id: str, payload: ProjectUpdate, _admin=Depends(require_roles("admin")), db=Depends(get_db)):
    if not payload.model_fields_set:
        raise HTTPException(status_code=400, detail="Nothing to update")
    project = load_project(db, project_id)
    changes = {}
    if "name" in payload.model_fields_set:
        name = (payload.name or "").strip()
        if len(name) < 2:
            raise HTTPException(status_code=400, detail="Name must be at least 2 characters")
        changes["name"] = name
    if "description" in payload.model_fields_set:
        changes["description"] = (payload.description or "").strip()
    if "status" in payload.model_fields_set:
        changes["status"] = validate_project_status(payload.status)
    manager_id = project["manager_id"]
    developer_ids = list(project.get("developer_ids") or [])
    if "manager_id" in payload.model_fields_set or "developer_ids" in payload.model_fields_set:
        manager_id, developer_ids = validate_members(
            db,
            payload.manager_id or str(project["manager_id"]),
            payload.developer_ids if payload.developer_ids is not None else [str(item) for item in developer_ids],
        )
        removed = set(project.get("developer_ids") or []) - set(developer_ids)
        if removed and db.tasks.count_documents(
            {"project_id": project["_id"], "assignee_id": {"$in": list(removed)}, "status": {"$ne": "completed"}}
        ):
            raise HTTPException(status_code=409, detail="Reassign open tasks before removing a developer")
        changes["manager_id"] = manager_id
        changes["developer_ids"] = developer_ids
    start_date = payload.start_date or project["start_date"]
    end_date = payload.end_date or project["end_date"]
    if "start_date" in payload.model_fields_set or "end_date" in payload.model_fields_set:
        start_date, end_date = validate_dates(start_date, end_date)
        changes["start_date"] = start_date
        changes["end_date"] = end_date
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    changes["updated_at"] = now()
    db.projects.update_one({"_id": project["_id"]}, {"$set": changes})
    return present(db, [load_project(db, project_id)])[0]


@router.delete("/{project_id}", status_code=204, summary="Delete project", operation_id="delete_project")
def delete_project(project_id: str, _admin=Depends(require_roles("admin")), db=Depends(get_db)):
    project = load_project(db, project_id)
    task_ids = [row["_id"] for row in db.tasks.find({"project_id": project["_id"]}, {"_id": 1})]
    if task_ids:
        db.comments.delete_many({"task_id": {"$in": task_ids}})
        db.activity.delete_many({"task_id": {"$in": task_ids}})
        db.notifications.delete_many({"task_id": {"$in": task_ids}})
        db.tasks.delete_many({"_id": {"$in": task_ids}})
    db.projects.delete_one({"_id": project["_id"]})

