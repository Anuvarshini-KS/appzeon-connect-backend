from fastapi import HTTPException

from app.helpers import PRIORITIES, PROJECT_STATUSES, TASK_STATUSES, ensure_choice, parse_day, parse_object_id


def load_user(db, user_id, label="User"):
    user = db.users.find_one({"_id": parse_object_id(user_id, label)})
    if user is None:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    return user


def load_project(db, project_id):
    project = db.projects.find_one({"_id": parse_object_id(project_id, "project id")})
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def load_task(db, task_id):
    task = db.tasks.find_one({"_id": parse_object_id(task_id, "task id")})
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


def project_scope(user):
    if user["role"] == "admin":
        return {}
    if user["role"] == "manager":
        return {"manager_id": user["_id"]}
    return {"developer_ids": user["_id"]}


def can_view_project(user, project) -> bool:
    if user["role"] == "admin":
        return True
    if user["role"] == "manager":
        return project.get("manager_id") == user["_id"]
    return user["_id"] in (project.get("developer_ids") or [])


def task_scope(user, db):
    if user["role"] == "admin":
        return {}
    if user["role"] == "manager":
        project_ids = db.projects.distinct("_id", {"manager_id": user["_id"]})
        return {"project_id": {"$in": project_ids}}
    return {"$or": [{"assignee_id": user["_id"]}, {"assignee_ids": user["_id"]}]}


def can_view_task(user, task, project) -> bool:
    if user["role"] == "admin":
        return True
    if user["role"] == "manager":
        return project is not None and project.get("manager_id") == user["_id"]
    uid = user["_id"]
    if task.get("assignee_id") == uid:
        return True
    return uid in (task.get("assignee_ids") or [])


def can_manage_tasks(user, project) -> bool:
    if user["role"] == "admin":
        return True
    return user["role"] == "manager" and project.get("manager_id") == user["_id"]


def can_manage_project(user, project) -> bool:
    if user["role"] == "admin":
        return True
    return user["role"] == "manager" and project.get("manager_id") == user["_id"]


def require_project_visible(user, project):
    if not can_view_project(user, project):
        raise HTTPException(status_code=404, detail="Project not found")


def require_task_visible(user, task, project):
    if not can_view_task(user, task, project):
        raise HTTPException(status_code=404, detail="Task not found")


def validate_members(db, manager_id, developer_ids):
    manager = load_user(db, manager_id, "Project manager")
    if manager["role"] != "manager":
        raise HTTPException(status_code=400, detail="The project manager must have the manager role")
    developers = []
    seen = set()
    for developer_id in developer_ids:
        if developer_id in seen:
            continue
        seen.add(developer_id)
        person = load_user(db, developer_id, "Developer")
        if person["role"] != "developer":
            raise HTTPException(status_code=400, detail="Only developers can be added to a project team")
        developers.append(person["_id"])
    return manager["_id"], developers


def validate_dates(start_date, end_date, start_label="Start date", end_label="End date"):
    try:
        start = parse_day(start_date)
        end = parse_day(end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if end < start:
        raise HTTPException(status_code=400, detail=f"{end_label} cannot be before {start_label.lower()}")
    return start, end


def validate_task_choices(status, priority):
    return ensure_choice(status, TASK_STATUSES, "Status"), ensure_choice(priority, PRIORITIES, "Priority")


def validate_project_status(status):
    return ensure_choice(status, PROJECT_STATUSES, "Status")


def allowed_assignees(project):
    """Developers on the project, plus the project manager (admin→PM, PM→devs)."""
    allowed = set(project.get("developer_ids") or [])
    if project.get("manager_id"):
        allowed.add(project["manager_id"])
    return allowed


def assignee_on_project(project, assignee_id, actor=None):
    assignee = parse_object_id(assignee_id, "assignee id")
    allowed = allowed_assignees(project)
    if assignee not in allowed:
        raise HTTPException(status_code=400, detail="Assign the task to the project manager or a developer on this project")
    # Project managers may only assign work to developers on their project.
    if actor and actor.get("role") == "manager" and assignee == project.get("manager_id"):
        raise HTTPException(status_code=400, detail="Assign the task to a developer on this project")
    return assignee


def resolve_assignees(project, assignee_ids=None, assignee_id=None, actor=None):
    raw = list(assignee_ids or [])
    if not raw and assignee_id:
        raw = [assignee_id]
    if not raw:
        raise HTTPException(status_code=400, detail="Choose at least one assignee")
    resolved = []
    seen = set()
    for value in raw:
        person = assignee_on_project(project, value, actor=actor)
        if person in seen:
            continue
        seen.add(person)
        resolved.append(person)
    return resolved[0], resolved
