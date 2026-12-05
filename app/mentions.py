import re

from app.helpers import now

MENTION_RE = re.compile(r"@(\w+)")

def extract_mentions(content: str):
    """Return list of raw mention strings like 'Sara' from '@Sara hi'."""
    if not content:
        return []
    return MENTION_RE.findall(content)

def first_name_of(full_name: str) -> str:
    if not full_name:
        return ""
    return full_name.strip().split()[0]

def find_mentioned_users(db, content: str, from_user_id, exclude_ids=None):
    """
    Find users mentioned in comment content.
    Matching is case-insensitive on first name prefix or full first word.
    Example: '@a' matches 'Alex', 'Anu', '@Asha' matches 'Asha Patel'.
    Here content contains full mention words like '@Sara', so we match first name exactly.
    @sara, @Sara, @SARA all match Sara Kapoor.
    """
    exclude_ids = set(exclude_ids or [])
    raw = extract_mentions(content)
    if not raw:
        return []
    wanted = {word.lower() for word in raw if word.strip()}
    if not wanted:
        return []
    # Load all users (small team) and match by first name
    candidates = list(db.users.find({}, {"name": 1}))
    matched = {}
    for user in candidates:
        uid = user["_id"]
        if uid == from_user_id or uid in exclude_ids:
            continue
        fname = first_name_of(user.get("name") or "").lower()
        if fname in wanted:
            matched[uid] = user
    return list(matched.values())

STATUS_LABELS = {
    "pending": "To Do",
    "to_be_discussed": "To Be Discussed",
    "on_hold": "On Hold",
    "in_progress": "In Progress",
    "in_review": "In Review",
    "completed": "Completed",
}


def create_status_change_notification(db, task_doc, project, from_user, old_status, new_status):
    """Notify the project manager when a task status changes."""
    if not project:
        return None
    manager_id = project.get("manager_id")
    if not manager_id or manager_id == from_user["_id"]:
        return None
    detail = f"{STATUS_LABELS.get(old_status, old_status)} → {STATUS_LABELS.get(new_status, new_status)}"
    doc = {
        "user_id": manager_id,
        "from_user_id": from_user["_id"],
        "type": "status_change",
        "task_id": task_doc["_id"],
        "task_title": task_doc.get("title") or "",
        "comment_preview": detail,
        "is_read": False,
        "created_at": now(),
    }
    result = db.notifications.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


def create_assignment_notifications(db, task_doc, from_user, assignee_ids, previous_ids=None):
    """Notify newly assigned people: 'This task is assigned to you'."""
    previous = {item for item in (previous_ids or []) if item}
    targets = []
    seen = set()
    for assignee_id in assignee_ids or []:
        if not assignee_id or assignee_id in seen:
            continue
        seen.add(assignee_id)
        if assignee_id == from_user["_id"]:
            continue
        if assignee_id in previous:
            continue
        targets.append(assignee_id)
    if not targets:
        return []
    stamp = now()
    title = task_doc.get("title") or "a task"
    notifications = []
    for user_id in targets:
        doc = {
            "user_id": user_id,
            "from_user_id": from_user["_id"],
            "type": "assignment",
            "task_id": task_doc["_id"],
            "task_title": title,
            "comment_preview": f"This task is assigned to you: {title}",
            "is_read": False,
            "created_at": stamp,
        }
        result = db.notifications.insert_one(doc)
        doc["_id"] = result.inserted_id
        notifications.append(doc)
    return notifications


def create_mention_notifications(db, comment_doc, from_user, task_doc):
    """
    Create notification docs for each mentioned user (except the author).
    Returns list of inserted notifications.
    """
    content = comment_doc.get("content") or ""
    mentioned = find_mentioned_users(db, content, from_user["_id"])
    if not mentioned:
        return []
    stamp = now()
    notifications = []
    for mentioned_user in mentioned:
        # Avoid duplicate if same user mentioned twice in one comment
        doc = {
            "user_id": mentioned_user["_id"],
            "from_user_id": from_user["_id"],
            "type": "mention",
            "task_id": comment_doc["task_id"],
            "comment_id": comment_doc["_id"],
            "task_title": task_doc.get("title") if task_doc else "",
            "comment_preview": content[:140],
            "is_read": False,
            "created_at": stamp,
        }
        result = db.notifications.insert_one(doc)
        doc["_id"] = result.inserted_id
        notifications.append(doc)
    return notifications

def get_mention_suggestions(db, current_user, query: str, task_id=None):
    """
    Return users matching prefix query for @ suggestions.
    - If task_id given, limit to project team (manager + developers) + assignee.
    - Query is case-insensitive prefix on first name or full name.
    - Example: q='a' -> returns Alex, Anu, Asha...
    """
    q = (query or "").strip().lower()
    # Build candidate list
    candidate_ids = None
    if task_id:
        from app.access import load_task, require_task_visible
        task = load_task(db, task_id)
        project = db.projects.find_one({"_id": task.get("project_id")})
        require_task_visible(current_user, task, project)
        ids = set()
        if project:
            if project.get("manager_id"):
                ids.add(project["manager_id"])
            ids.update(project.get("developer_ids") or [])
        if task.get("assignee_id"):
            ids.add(task["assignee_id"])
        for assignee in task.get("assignee_ids") or []:
            ids.add(assignee)
        if task.get("project_id") is None:
            ids.add(current_user["_id"])
        candidate_ids = list(ids)
    # Fetch users
    if candidate_ids is not None:
        if not candidate_ids:
            return []
        users = list(db.users.find({"_id": {"$in": candidate_ids}}, {"name": 1}))
    else:
        users = list(db.users.find({}, {"name": 1}))
    results = []
    for u in users:
        if u["_id"] == current_user["_id"]:
            continue
        name = u.get("name") or ""
        fname = first_name_of(name)
        lname = name.lower()
        lf = fname.lower()
        if not q:
            match = True
        else:
            # prefix match on first name or full name
            match = lf.startswith(q) or lname.startswith(q) or lname.lower().startswith(q) or q in lname.split()
            # Also allow typing first letter of first and last? q single letter matches if first name starts with it
            if len(q) == 1:
                match = lf.startswith(q)
        if match:
            results.append({"id": str(u["_id"]), "name": name, "first_name": fname})
    # Sort by name for deterministic display
    results.sort(key=lambda x: x["name"].lower())
    # Return max 6 suggestions
    return results[:6]
