from fastapi import APIRouter, Depends, HTTPException

from app.database import get_db
from app.helpers import parse_object_id
from app.serialize import notification_out
from app.utils.security import get_current_user

router = APIRouter()


def _present(db, rows):
    user_ids = [row.get("from_user_id") for row in rows if row.get("from_user_id")]
    users = {row["_id"]: row for row in db.users.find({"_id": {"$in": user_ids}}, {"name": 1})}
    return [notification_out(row, users) for row in rows]


@router.get("", summary="List notifications", operation_id="list_notifications")
def list_notifications(limit: int = 20, user=Depends(get_current_user), db=Depends(get_db)):
    limit = min(max(limit, 1), 50)
    rows = list(db.notifications.find({"user_id": user["_id"]}).sort("created_at", -1).limit(limit))
    unread = db.notifications.count_documents({"user_id": user["_id"], "is_read": False})
    return {"items": _present(db, rows), "unread": unread, "total": len(rows)}


@router.get("/unread-count", summary="Get unread count", operation_id="get_unread_count")
def unread_count(user=Depends(get_current_user), db=Depends(get_db)):
    count = db.notifications.count_documents({"user_id": user["_id"], "is_read": False})
    return {"count": count}


@router.patch("/read-all", summary="Mark all notifications read", operation_id="mark_all_notifications_read")
def mark_all_read(user=Depends(get_current_user), db=Depends(get_db)):
    result = db.notifications.update_many(
        {"user_id": user["_id"], "is_read": False},
        {"$set": {"is_read": True}},
    )
    return {"modified": result.modified_count}


@router.patch("/{notification_id}/read", summary="Mark notification read", operation_id="mark_notification_read")
def mark_read(notification_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    nid = parse_object_id(notification_id, "notification id")
    row = db.notifications.find_one({"_id": nid, "user_id": user["_id"]})
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    db.notifications.update_one({"_id": nid}, {"$set": {"is_read": True}})
    row["is_read"] = True
    return _present(db, [row])[0]


@router.delete("/{notification_id}", status_code=204, summary="Delete notification", operation_id="delete_notification")
def delete_notification(notification_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    nid = parse_object_id(notification_id, "notification id")
    result = db.notifications.delete_one({"_id": nid, "user_id": user["_id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
