from datetime import timedelta

from bson import ObjectId

from app.database import database
from app.helpers import now, today_str
from app.utils.security import hash_password

DEMO_ACCOUNTS = [
    ("admin@appzeon.dev", "Anu Varshini", "admin"),
    ("manager@appzeon.dev", "Uthayaa", "manager"),
    ("meera@appzeon.dev", "Meera", "manager"),
    ("sharavanan@appzeon.dev", "Sharavanan", "developer"),
    ("hasu@appzeon.dev", "Hasu", "developer"),
    ("priya@appzeon.dev", "Priya", "developer"),
    ("rohith@appzeon.dev", "Rohith", "developer"),
]


def sync_demo_names():
    """Rename existing demo accounts to the current team without wiping data."""
    database.users.update_one({"email": "admin@appzeon.dev"}, {"$set": {"name": "Anu Varshini", "role": "admin"}})
    database.users.update_one({"email": "manager@appzeon.dev"}, {"$set": {"name": "Uthayaa", "role": "manager"}})
    migrations = [
        ("sara@appzeon.dev", "sharavanan@appzeon.dev", "Sharavanan"),
        ("tom@appzeon.dev", "hasu@appzeon.dev", "Hasu"),
        ("lisa@appzeon.dev", "priya@appzeon.dev", "Priya"),
    ]
    for old_email, new_email, name in migrations:
        existing_new = database.users.find_one({"email": new_email})
        if existing_new:
            database.users.update_one({"_id": existing_new["_id"]}, {"$set": {"name": name}})
            continue
        database.users.update_one({"email": old_email}, {"$set": {"email": new_email, "name": name}})
    database.users.update_one({"email": "mika@appzeon.dev"}, {"$set": {"name": "Rohith", "email": "rohith@appzeon.dev"}})
    database.users.update_one({"email": "rohith@appzeon.dev"}, {"$set": {"name": "Rohith", "role": "developer"}})
    for email, name, role in DEMO_ACCOUNTS:
        database.users.update_one({"email": email}, {"$set": {"name": name, "role": role}})


def ensure_second_manager():
    """Keep at least two project managers for the Admin → PM → Developer flow."""
    password_hash = hash_password("Password123")
    meera = database.users.find_one({"email": "meera@appzeon.dev"})
    if meera is None:
        meera_id = database.users.insert_one(
            {
                "name": "Meera",
                "email": "meera@appzeon.dev",
                "password_hash": password_hash,
                "role": "manager",
                "created_at": now(),
            }
        ).inserted_id
    else:
        meera_id = meera["_id"]
        database.users.update_one({"_id": meera_id}, {"$set": {"name": "Meera", "role": "manager"}})

    uthayaa = database.users.find_one({"email": "manager@appzeon.dev"})
    if not uthayaa:
        return
    # Split sample projects across the two PMs when Meera has none yet.
    if database.projects.count_documents({"manager_id": meera_id}) == 0:
        for name in ("Brand Refresh", "API Integration"):
            database.projects.update_one({"name": name}, {"$set": {"manager_id": meera_id}})


def seed_if_empty():
    sync_demo_names()
    if database.users.count_documents({}):
        ensure_second_manager()
        return
    stamp = now()
    password_hash = hash_password("Password123")
    admin_id = ObjectId()
    manager_id = ObjectId()
    manager2_id = ObjectId()
    sharavanan_id = ObjectId()
    hasu_id = ObjectId()
    priya_id = ObjectId()
    rohith_id = ObjectId()
    people = [
        (admin_id, "Anu Varshini", "admin@appzeon.dev", "admin", 40),
        (manager_id, "Uthayaa", "manager@appzeon.dev", "manager", 30),
        (manager2_id, "Meera", "meera@appzeon.dev", "manager", 28),
        (sharavanan_id, "Sharavanan", "sharavanan@appzeon.dev", "developer", 24),
        (hasu_id, "Hasu", "hasu@appzeon.dev", "developer", 22),
        (priya_id, "Priya", "priya@appzeon.dev", "developer", 18),
        (rohith_id, "Rohith", "rohith@appzeon.dev", "developer", 16),
    ]
    database.users.insert_many(
        [
            {
                "_id": user_id,
                "name": name,
                "email": email,
                "password_hash": password_hash,
                "role": role,
                "created_at": stamp - timedelta(days=age),
            }
            for user_id, name, email, role, age in people
        ]
    )
    developers = [sharavanan_id, hasu_id, priya_id, rohith_id]
    flow_id = ObjectId()
    brand_id = ObjectId()
    api_id = ObjectId()
    mobile_id = ObjectId()
    today = today_str()

    def day(offset):
        from datetime import date

        return (date.fromisoformat(today) + timedelta(days=offset)).isoformat()

    database.projects.insert_many(
        [
            {
                "_id": flow_id,
                "name": "FlowTask App",
                "description": "Ship the team workspace used to track projects and tasks.",
                "status": "active",
                "manager_id": manager_id,
                "developer_ids": developers,
                "start_date": day(-21),
                "end_date": day(40),
                "created_at": stamp - timedelta(days=21),
                "updated_at": stamp,
            },
            {
                "_id": brand_id,
                "name": "Brand Refresh",
                "description": "Update the visual system and marketing site.",
                "status": "active",
                "manager_id": manager2_id,
                "developer_ids": [sharavanan_id, hasu_id, priya_id],
                "start_date": day(-14),
                "end_date": day(20),
                "created_at": stamp - timedelta(days=14),
                "updated_at": stamp - timedelta(days=1),
            },
            {
                "_id": api_id,
                "name": "API Integration",
                "description": "Connect billing and notification services.",
                "status": "active",
                "manager_id": manager2_id,
                "developer_ids": [hasu_id, priya_id],
                "start_date": day(-10),
                "end_date": day(25),
                "created_at": stamp - timedelta(days=10),
                "updated_at": stamp - timedelta(days=2),
            },
            {
                "_id": mobile_id,
                "name": "Mobile App",
                "description": "Prepare the responsive task views for smaller screens.",
                "status": "planning",
                "manager_id": manager_id,
                "developer_ids": developers,
                "start_date": day(3),
                "end_date": day(60),
                "created_at": stamp - timedelta(days=4),
                "updated_at": stamp - timedelta(days=4),
            },
        ]
    )

    showcase = [
        ("Redesign onboarding flow", "Make the first-run path shorter.", flow_id, sharavanan_id, "high", "in_progress", -6, 5, 1),
        ("API documentation update", "Document the task and project endpoints.", brand_id, hasu_id, "medium", "in_review", -4, 8, 2),
        ("Fix checkout bug #438", "Totals drop the discount when a coupon is applied.", api_id, priya_id, "critical", "in_progress", -3, -1, 0),
        ("Mobile responsive testing", "Check the task list on a phone-sized screen.", mobile_id, hasu_id, "low", "pending", -2, 12, 3),
        ("User analytics dashboard", "Show completion and overdue counts from live tasks.", flow_id, sharavanan_id, "high", "completed", -12, -3, 4),
        ("Prepare sprint review", "Collect what shipped and what is still blocked.", flow_id, hasu_id, "medium", "in_progress", -1, 2, 1),
        ("Audit notification copy", "Remove the leftover placeholder text.", brand_id, priya_id, "low", "completed", -9, -2, 5),
        ("Map webhook retries", "Decide which failures should retry automatically.", api_id, sharavanan_id, "high", "pending", -1, 6, 2),
        ("Plan FlowTask sprint", "Admin hands planning work to the PM.", flow_id, manager_id, "high", "pending", -1, 4, 1),
    ]
    task_ids = []
    task_docs = []
    for title, description, project_id, assignee_id, priority, status, start_offset, due_offset, age in showcase:
        task_id = ObjectId()
        task_ids.append(task_id)
        created = stamp - timedelta(days=age)
        task_docs.append(
            {
                "_id": task_id,
                "title": title,
                "description": description,
                "project_id": project_id,
                "assignee_id": assignee_id,
                "assignee_ids": [assignee_id],
                "priority": priority,
                "status": status,
                "start_date": day(start_offset),
                "due_date": day(due_offset),
                "created_at": created,
                "updated_at": stamp - timedelta(hours=age),
            }
        )
    history = []
    for offset in range(6, -1, -1):
        created = stamp - timedelta(days=offset, hours=3)
        status = "completed" if offset % 2 == 0 else "pending"
        assignee = developers[offset % len(developers)]
        history.append(
            {
                "_id": ObjectId(),
                "title": f"Weekly planning note {7 - offset}",
                "description": "Generated sample work so the weekly chart uses real records.",
                "project_id": flow_id,
                "assignee_id": assignee,
                "assignee_ids": [assignee],
                "priority": "medium",
                "status": status,
                "start_date": day(-offset),
                "due_date": day(-offset + 2),
                "created_at": created,
                "updated_at": created + timedelta(hours=5),
            }
        )
    database.tasks.insert_many(task_docs + history)
    database.comments.insert_many(
        [
            {
                "task_id": task_ids[0],
                "user_id": sharavanan_id,
                "content": "hi mam i done this",
                "created_at": stamp - timedelta(hours=8),
            },
            {
                "task_id": task_ids[0],
                "user_id": manager_id,
                "content": "Hi @Sharavanan please check overdue task @Priya",
                "created_at": stamp - timedelta(hours=3),
            },
            {
                "task_id": task_ids[0],
                "user_id": sharavanan_id,
                "content": "@Priya hiiii",
                "created_at": stamp - timedelta(hours=1),
            },
        ]
    )
    database.activity.insert_many(
        [
            {
                "task_id": task_ids[0],
                "user_id": manager_id,
                "action": "created",
                "detail": "Task created and assigned to Sharavanan",
                "created_at": stamp - timedelta(days=1),
            },
            {
                "task_id": task_ids[0],
                "user_id": sharavanan_id,
                "action": "status_changed",
                "detail": "Pending → In Progress",
                "created_at": stamp - timedelta(hours=10),
            },
            {
                "task_id": task_ids[2],
                "user_id": priya_id,
                "action": "status_changed",
                "detail": "Pending → In Progress",
                "created_at": stamp - timedelta(hours=6),
            },
        ]
    )
    print("Seeded demo accounts. Password: Password123")
    print("  admin@appzeon.dev (Anu Varshini) — Admin")
    print("  manager@appzeon.dev (Uthayaa) — Project Manager")
    print("  meera@appzeon.dev (Meera) — Project Manager")
    print("  sharavanan@ / hasu@ / priya@ / rohith@appzeon.dev — Developers")
