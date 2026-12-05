import socket

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import MONGODB_DB, MONGODB_URI

_original_getaddrinfo = socket.getaddrinfo


def _prefer_ipv4(host, port, family=0, type=0, proto=0, flags=0):
    """Use IPv4 when it exists. This network advertises a NAT64 address that fails the Atlas TLS handshake."""
    results = _original_getaddrinfo(host, port, family, type, proto, flags)
    if family == socket.AF_INET6:
        return results
    ipv4 = [item for item in results if item[0] == socket.AF_INET]
    return ipv4 or results


socket.getaddrinfo = _prefer_ipv4

client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=8000)
database = client[MONGODB_DB]


def get_db():
    yield database


def check_database():
    try:
        client.admin.command("ping")
    except PyMongoError as exc:
        return False, str(exc)
    return True, None


def ensure_indexes():
    database.users.create_index("email", unique=True)
    database.users.create_index("name")
    database.projects.create_index("manager_id")
    database.projects.create_index("developer_ids")
    database.projects.create_index("status")
    database.projects.create_index("name")
    database.tasks.create_index([("assignee_id", 1), ("status", 1)])
    database.tasks.create_index([("project_id", 1), ("status", 1)])
    database.tasks.create_index("due_date")
    database.tasks.create_index("priority")
    database.tasks.create_index("title")
    database.comments.create_index([("task_id", 1), ("created_at", 1)])
    database.activity.create_index([("task_id", 1), ("created_at", -1)])
    database.notifications.create_index([("user_id", 1), ("created_at", -1)])
    database.notifications.create_index([("user_id", 1), ("is_read", 1), ("created_at", -1)])
    database.notifications.create_index("task_id")
    database.notifications.create_index("comment_id")
