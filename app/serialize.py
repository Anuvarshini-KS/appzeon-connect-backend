from app.checklist import checklist_out
from app.helpers import is_overdue, iso


def user_out(user) -> dict:
    return {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "created_at": iso(user.get("created_at")),
    }


def project_out(project, users=None, task_counts=None) -> dict:
    users = users or {}
    manager = users.get(project.get("manager_id"))
    developers = []
    for developer_id in project.get("developer_ids") or []:
        person = users.get(developer_id)
        if person:
            developers.append({"id": str(person["_id"]), "name": person["name"]})
    counts = (task_counts or {}).get(project["_id"], {"total": 0, "completed": 0})
    return {
        "id": str(project["_id"]),
        "name": project["name"],
        "description": project.get("description") or "",
        "status": project.get("status"),
        "manager_id": str(project["manager_id"]) if project.get("manager_id") else None,
        "manager_name": manager["name"] if manager else None,
        "developers": developers,
        "developer_ids": [str(item) for item in project.get("developer_ids") or []],
        "start_date": project.get("start_date"),
        "end_date": project.get("end_date"),
        "task_count": counts["total"],
        "completed_count": counts["completed"],
        "created_at": iso(project.get("created_at")),
        "updated_at": iso(project.get("updated_at")),
    }


def task_assignee_ids(task):
    ids = list(task.get("assignee_ids") or [])
    if not ids and task.get("assignee_id"):
        ids = [task["assignee_id"]]
    return ids


def task_out(task, projects=None, users=None) -> dict:
    projects = projects or {}
    users = users or {}
    project = projects.get(task.get("project_id"))
    assignee_ids = task_assignee_ids(task)
    assignees = [users[item] for item in assignee_ids if item in users]
    primary = assignees[0] if assignees else users.get(task.get("assignee_id"))
    return {
        "id": str(task["_id"]),
        "title": task["title"],
        "description": task.get("description") or "",
        "checklist": checklist_out(task.get("checklist")),
        "project_id": str(task["project_id"]) if task.get("project_id") else None,
        "project_name": project["name"] if project else None,
        "assignee_id": str(assignee_ids[0]) if assignee_ids else (str(task["assignee_id"]) if task.get("assignee_id") else None),
        "assignee_name": primary["name"] if primary else None,
        "assignee_ids": [str(item) for item in assignee_ids],
        "assignees": [{"id": str(person["_id"]), "name": person.get("name")} for person in assignees],
        "priority": task.get("priority"),
        "status": task.get("status"),
        "start_date": task.get("start_date"),
        "due_date": task.get("due_date"),
        "overdue": is_overdue(task),
        "created_at": iso(task.get("created_at")),
        "updated_at": iso(task.get("updated_at")),
    }


def comment_out(comment, users=None) -> dict:
    users = users or {}
    author = users.get(comment.get("user_id"))
    return {
        "id": str(comment["_id"]),
        "task_id": str(comment["task_id"]),
        "user_id": str(comment["user_id"]),
        "author_name": author["name"] if author else None,
        "content": comment["content"],
        "created_at": iso(comment.get("created_at")),
    }


def activity_out(entry, users=None) -> dict:
    users = users or {}
    actor = users.get(entry.get("user_id"))
    return {
        "id": str(entry["_id"]),
        "task_id": str(entry["task_id"]),
        "user_id": str(entry["user_id"]) if entry.get("user_id") else None,
        "actor_name": actor["name"] if actor else None,
        "action": entry.get("action"),
        "detail": entry.get("detail") or "",
        "created_at": iso(entry.get("created_at")),
    }


def notification_out(entry, users=None) -> dict:
    users = users or {}
    sender = users.get(entry.get("from_user_id"))
    return {
        "id": str(entry["_id"]),
        "user_id": str(entry["user_id"]) if entry.get("user_id") else None,
        "from_user_id": str(entry["from_user_id"]) if entry.get("from_user_id") else None,
        "from_name": sender["name"] if sender else None,
        "type": entry.get("type"),
        "task_id": str(entry["task_id"]) if entry.get("task_id") else None,
        "task_title": entry.get("task_title") or "",
        "comment_id": str(entry["comment_id"]) if entry.get("comment_id") else None,
        "comment_preview": (entry.get("comment_preview") or "")[:200],
        "is_read": bool(entry.get("is_read", False)),
        "created_at": iso(entry.get("created_at")),
    }
