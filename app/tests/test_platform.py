from datetime import date, timedelta

from app.database import database
from app.helpers import now
from app.utils.security import hash_password


def make_user(name, email, role):
    result = database.users.insert_one(
        {"name": name, "email": email, "password_hash": hash_password("Password123"), "role": role, "created_at": now()}
    )
    return result.inserted_id


def auth_header(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def day(offset=0):
    return (date.today() + timedelta(days=offset)).isoformat()


def test_register_login_and_reject_bad_password(client):
    created = client.post(
        "/api/auth/register",
        json={"name": "Ada West", "email": "Ada@Appzeon.dev", "password": "Password123"},
    )
    assert created.status_code == 201
    assert created.json()["user"]["role"] == "developer"
    assert created.json()["user"]["email"] == "ada@appzeon.dev"
    token = created.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert client.post("/api/auth/login", json={"email": "ada@appzeon.dev", "password": "wrong-pass"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/register", json={"name": "Ada West", "email": "ada@appzeon.dev", "password": "Password123"}).status_code == 409


def test_developer_cannot_create_project(client):
    make_user("Ned Cole", "ned@test.dev", "developer")
    headers = auth_header(client, "ned@test.dev")
    response = client.post(
        "/api/projects",
        json={"name": "Side work", "manager_id": "x", "start_date": day(), "end_date": day(1)},
        headers=headers,
    )
    assert response.status_code == 403


def test_task_access_is_limited_to_the_assignee(client):
    admin_id = make_user("Ava Stone", "ava@test.dev", "admin")
    manager_id = make_user("Priya Nair", "priya@test.dev", "manager")
    owner_id = make_user("Sara Kapoor", "sara@test.dev", "developer")
    other_id = make_user("Tom Brooks", "tom@test.dev", "developer")
    admin = auth_header(client, "ava@test.dev")
    manager = auth_header(client, "priya@test.dev")
    sara = auth_header(client, "sara@test.dev")
    tom = auth_header(client, "tom@test.dev")
    project = client.post(
        "/api/projects",
        json={
            "name": "FlowTask App",
            "description": "Workspace",
            "status": "active",
            "manager_id": str(manager_id),
            "developer_ids": [str(owner_id), str(other_id)],
            "start_date": day(-1),
            "end_date": day(10),
        },
        headers=admin,
    )
    assert project.status_code == 201, project.text
    task = client.post(
        "/api/tasks",
        json={
            "title": "Redesign onboarding flow",
            "project_id": project.json()["id"],
            "assignee_id": str(owner_id),
            "priority": "high",
            "status": "pending",
            "start_date": day(-1),
            "due_date": day(4),
        },
        headers=manager,
    )
    assert task.status_code == 201, task.text
    task_id = task.json()["id"]
    assert client.get(f"/api/tasks/{task_id}", headers=tom).status_code == 404
    blocked = client.patch(f"/api/tasks/{task_id}", json={"status": "on_hold"}, headers=sara)
    assert blocked.status_code == 403
    moved = client.patch(f"/api/tasks/{task_id}", json={"status": "in_review"}, headers=sara)
    assert moved.status_code == 200
    assert moved.json()["status"] == "in_review"
    # Developers submit for review; they cannot mark completed
    done = client.patch(f"/api/tasks/{task_id}", json={"status": "completed"}, headers=sara)
    assert done.status_code == 403
    completed = client.patch(f"/api/tasks/{task_id}", json={"status": "completed"}, headers=manager)
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    note = client.post("/api/comments", json={"task_id": task_id, "content": "Ready for the next pass."}, headers=sara)
    assert note.status_code == 201
    activity = client.get(f"/api/activity?task_id={task_id}", headers=manager)
    assert activity.status_code == 200
    assert any(item["action"] == "status_changed" for item in activity.json())
    assert admin_id and other_id


def test_numbered_description_becomes_checklist(client):
    make_user("Admin Lee", "adminlee@test.dev", "admin")
    manager_id = make_user("Mgr Lee", "mgrlee@test.dev", "manager")
    developer_id = make_user("Dev Lee", "devlee@test.dev", "developer")
    admin = auth_header(client, "adminlee@test.dev")
    developer = auth_header(client, "devlee@test.dev")
    project = client.post(
        "/api/projects",
        json={
            "name": "Checklist Project",
            "manager_id": str(manager_id),
            "developer_ids": [str(developer_id)],
            "start_date": day(-1),
            "end_date": day(10),
        },
        headers=admin,
    )
    assert project.status_code == 201, project.text
    task = client.post(
        "/api/tasks",
        json={
            "title": "Login page work",
            "description": "Build the login flow\n1. Create form\n2. Wire API\n3. Test accuracy\n  Solid\n  Stripes\n4. Ship",
            "project_id": project.json()["id"],
            "assignee_id": str(developer_id),
            "priority": "medium",
            "status": "in_progress",
            "start_date": day(),
            "due_date": day(5),
        },
        headers=admin,
    )
    assert task.status_code == 201, task.text
    body = task.json()
    assert len(body["checklist"]) == 6
    assert body["checklist"][0]["text"] == "Create form"
    assert body["checklist"][3]["text"] == "Solid"
    assert body["checklist"][3]["level"] == 1
    item_id = body["checklist"][0]["id"]
    toggled = client.patch(f"/api/tasks/{body['id']}/checklist/{item_id}", json={"done": True}, headers=developer)
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["checklist"][0]["done"] is True


def test_invalid_project_dates_are_rejected(client):
    make_user("Ivy Chen", "ivy@test.dev", "admin")
    manager_id = make_user("Leo Park", "leo@test.dev", "manager")
    headers = auth_header(client, "ivy@test.dev")
    response = client.post(
        "/api/projects",
        json={
            "name": "Bad dates",
            "manager_id": str(manager_id),
            "developer_ids": [],
            "start_date": day(5),
            "end_date": day(1),
        },
        headers=headers,
    )
    assert response.status_code == 400


def test_assignment_creates_notification(client):
    make_user("Notify Admin", "notifyadmin@test.dev", "admin")
    manager_id = make_user("Notify PM", "notifypm@test.dev", "manager")
    developer_id = make_user("Notify Dev", "notifydev@test.dev", "developer")
    admin = auth_header(client, "notifyadmin@test.dev")
    developer = auth_header(client, "notifydev@test.dev")
    project = client.post(
        "/api/projects",
        json={
            "name": "Notify Project",
            "manager_id": str(manager_id),
            "developer_ids": [str(developer_id)],
            "start_date": day(),
            "end_date": day(10),
            "status": "active",
        },
        headers=admin,
    )
    assert project.status_code == 201, project.text
    task = client.post(
        "/api/tasks",
        json={
            "title": "Assigned login work",
            "project_id": project.json()["id"],
            "assignee_id": str(developer_id),
            "assignee_ids": [str(developer_id)],
            "priority": "medium",
            "status": "pending",
            "start_date": day(),
            "due_date": day(4),
        },
        headers=admin,
    )
    assert task.status_code == 201, task.text
    notes = client.get("/api/notifications", headers=developer)
    assert notes.status_code == 200
    items = notes.json()["items"]
    assert any(item["type"] == "assignment" and "assigned to you" in (item.get("comment_preview") or "").lower() for item in items)


def test_admin_pm_developer_assignment_flow(client):
    """
    Flow test cases (one admin, multiple PMs, developers):

    1. Admin cannot create another admin; only PM/developer roles are assignable.
    2. Admin role cannot be changed or removed.
    3. Admin creates a project and assigns it to PM A.
    4. PM cannot create projects (admin only); admin assigns a project to PM B.
    5. Admin assigns a task to the project manager.
    6. PM assigns a task to a developer on that project.
    7. Developer can update status / submit for review; cannot complete; PM cannot assign to themselves.
    8. One PM can own multiple projects.
    """
    admin_id = make_user("Flow Admin", "flowadmin@test.dev", "admin")
    pm_a = make_user("PM Alpha", "pmalpha@test.dev", "manager")
    pm_b = make_user("PM Beta", "pmbeta@test.dev", "manager")
    dev = make_user("Dev Flow", "devflow@test.dev", "developer")
    admin = auth_header(client, "flowadmin@test.dev")
    alpha = auth_header(client, "pmalpha@test.dev")
    beta = auth_header(client, "pmbeta@test.dev")
    developer = auth_header(client, "devflow@test.dev")

    # 1) Admin cannot create another admin
    blocked_admin = client.post(
        "/api/users",
        json={"name": "Second Admin", "email": "secondadmin@appzeon.dev", "password": "Password123", "role": "admin"},
        headers=admin,
    )
    assert blocked_admin.status_code == 400

    # 2) Admin role locked
    assert client.patch(f"/api/users/{admin_id}", json={"role": "manager"}, headers=admin).status_code == 400
    assert client.delete(f"/api/users/{admin_id}", headers=admin).status_code == 400

    # 3) Admin creates project for PM A
    project_a = client.post(
        "/api/projects",
        json={
            "name": "Alpha Delivery",
            "manager_id": str(pm_a),
            "developer_ids": [str(dev)],
            "start_date": day(),
            "end_date": day(14),
            "status": "active",
        },
        headers=admin,
    )
    assert project_a.status_code == 201, project_a.text
    assert project_a.json()["manager_id"] == str(pm_a)

    # 4) PM cannot create projects
    blocked_project = client.post(
        "/api/projects",
        json={
            "name": "Should Fail",
            "manager_id": str(pm_b),
            "developer_ids": [str(dev)],
            "start_date": day(),
            "end_date": day(20),
            "status": "active",
        },
        headers=beta,
    )
    assert blocked_project.status_code == 403
    project_b = client.post(
        "/api/projects",
        json={
            "name": "Beta Delivery",
            "manager_id": str(pm_b),
            "developer_ids": [str(dev)],
            "start_date": day(),
            "end_date": day(20),
            "status": "active",
        },
        headers=admin,
    )
    assert project_b.status_code == 201, project_b.text
    assert project_b.json()["manager_id"] == str(pm_b)

    # 8) Same PM owns another project from admin
    project_a2 = client.post(
        "/api/projects",
        json={
            "name": "Alpha Second",
            "manager_id": str(pm_a),
            "developer_ids": [str(dev)],
            "start_date": day(),
            "end_date": day(30),
            "status": "planning",
        },
        headers=admin,
    )
    assert project_a2.status_code == 201
    owned = client.get("/api/projects?limit=50", headers=alpha)
    assert owned.status_code == 200
    assert {item["name"] for item in owned.json()["items"]} >= {"Alpha Delivery", "Alpha Second"}
    assert "Beta Delivery" not in {item["name"] for item in owned.json()["items"]}

    # 5) Admin assigns task to PM
    admin_task = client.post(
        "/api/tasks",
        json={
            "title": "Plan sprint for Alpha",
            "project_id": project_a.json()["id"],
            "assignee_id": str(pm_a),
            "assignee_ids": [str(pm_a)],
            "priority": "high",
            "status": "pending",
            "start_date": day(),
            "due_date": day(3),
        },
        headers=admin,
    )
    assert admin_task.status_code == 201, admin_task.text
    assert admin_task.json()["assignee_id"] == str(pm_a)

    # 7) PM cannot assign task to themselves
    self_assign = client.post(
        "/api/tasks",
        json={
            "title": "Should fail",
            "project_id": project_a.json()["id"],
            "assignee_id": str(pm_a),
            "assignee_ids": [str(pm_a)],
            "priority": "medium",
            "status": "pending",
            "start_date": day(),
            "due_date": day(5),
        },
        headers=alpha,
    )
    assert self_assign.status_code == 400

    # 6) PM assigns task to developer
    pm_task = client.post(
        "/api/tasks",
        json={
            "title": "Build login page",
            "description": "1. Form\n2. API\n3. Tests",
            "project_id": project_a.json()["id"],
            "assignee_id": str(dev),
            "assignee_ids": [str(dev)],
            "priority": "high",
            "status": "pending",
            "start_date": day(),
            "due_date": day(7),
        },
        headers=alpha,
    )
    assert pm_task.status_code == 201, pm_task.text
    assert pm_task.json()["assignee_id"] == str(dev)
    assert len(pm_task.json()["checklist"]) == 3

    # 7) Developer updates status / submits for review (cannot complete)
    moved = client.patch(f"/api/tasks/{pm_task.json()['id']}", json={"status": "in_progress"}, headers=developer)
    assert moved.status_code == 200
    assert moved.json()["status"] == "in_progress"
    review = client.patch(f"/api/tasks/{pm_task.json()['id']}", json={"status": "in_review"}, headers=developer)
    assert review.status_code == 200
    assert review.json()["status"] == "in_review"
    assert client.patch(f"/api/tasks/{pm_task.json()['id']}", json={"status": "completed"}, headers=developer).status_code == 403
    assert client.patch(f"/api/tasks/{pm_task.json()['id']}", json={"status": "completed"}, headers=alpha).status_code == 200


def test_dashboard_uses_database_counts(client):
    make_user("Alex Morgan", "alex@test.dev", "admin")
    manager_id = make_user("Priya Nair", "priya2@test.dev", "manager")
    developer_id = make_user("Lisa Rao", "lisa@test.dev", "developer")
    admin = auth_header(client, "alex@test.dev")
    project = client.post(
        "/api/projects",
        json={
            "name": "API Integration",
            "manager_id": str(manager_id),
            "developer_ids": [str(developer_id)],
            "start_date": day(-2),
            "end_date": day(9),
        },
        headers=admin,
    )
    client.post(
        "/api/tasks",
        json={
            "title": "Map webhook retries",
            "project_id": project.json()["id"],
            "assignee_id": str(developer_id),
            "priority": "high",
            "status": "pending",
            "start_date": day(-2),
            "due_date": day(-1),
        },
        headers=admin,
    )
    board = client.get("/api/dashboard", headers=admin)
    assert board.status_code == 200
    body = board.json()
    assert body["projects"] == 1
    assert body["tasks"] == 1
    assert body["overdue"] == 1
    assert body["completion_rate"] == 0
