import re

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_db
from app.helpers import ASSIGNABLE_ROLES, ROLES, ensure_choice, now, page_window, paginated, parse_object_id
from app.schemas import ProfileUpdate, UserCreate, UserUpdate
from app.serialize import user_out
from app.utils.permissions import require_roles
from app.utils.security import get_current_user, hash_password
from pymongo.errors import DuplicateKeyError

router = APIRouter()


@router.get("/me", summary="Get profile", operation_id="get_profile")
def get_me(user=Depends(get_current_user)):
    return user_out(user)


@router.patch("/me", summary="Update / save profile", operation_id="update_profile")
def update_me(payload: ProfileUpdate, user=Depends(get_current_user), db=Depends(get_db)):
    if not payload.model_fields_set:
        raise HTTPException(status_code=400, detail="Nothing to update")
    changes = {}
    if "name" in payload.model_fields_set and payload.name:
        changes["name"] = payload.name
    if "password" in payload.model_fields_set and payload.password:
        changes["password_hash"] = hash_password(payload.password)
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    db.users.update_one({"_id": user["_id"]}, {"$set": changes})
    return user_out(db.users.find_one({"_id": user["_id"]}))


@router.get("", summary="List users", operation_id="list_users")
def list_users(
    page: int = 1,
    limit: int = 10,
    search: str = "",
    role: str = "",
    user=Depends(require_roles("admin", "manager")),
    db=Depends(get_db),
):
    page, limit, skip = page_window(page, limit)
    query = {}
    if role:
        query["role"] = ensure_choice(role, ROLES, "Role")
    if search.strip():
        query["name"] = {"$regex": re.escape(search.strip()), "$options": "i"}
    total = db.users.count_documents(query)
    rows = db.users.find(query).sort("name", 1).skip(skip).limit(limit)
    return paginated(total, page, limit, [user_out(row) for row in rows])


@router.post("", status_code=201, summary="Create user", operation_id="create_user")
def create_user(payload: UserCreate, _admin=Depends(require_roles("admin")), db=Depends(get_db)):
    role = ensure_choice(payload.role, ASSIGNABLE_ROLES, "Role")
    document = {
        "name": payload.name,
        "email": payload.email,
        "password_hash": hash_password(payload.password),
        "role": role,
        "created_at": now(),
    }
    try:
        result = db.users.insert_one(document)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="An account with that email already exists")
    document["_id"] = result.inserted_id
    return user_out(document)


@router.patch("/{user_id}", summary="Update / save user", operation_id="update_user")
def update_user(user_id: str, payload: UserUpdate, actor=Depends(require_roles("admin")), db=Depends(get_db)):
    if not payload.model_fields_set:
        raise HTTPException(status_code=400, detail="Nothing to update")
    target = db.users.find_one({"_id": parse_object_id(user_id, "user id")})
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target["role"] == "admin":
        raise HTTPException(status_code=400, detail="The admin account role cannot be changed")
    changes = {}
    if payload.name:
        changes["name"] = payload.name
    if payload.role:
        role = ensure_choice(payload.role, ASSIGNABLE_ROLES, "Role")
        changes["role"] = role
    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update")
    db.users.update_one({"_id": target["_id"]}, {"$set": changes})
    return user_out(db.users.find_one({"_id": target["_id"]}))


@router.delete("/{user_id}", status_code=204, summary="Delete user", operation_id="delete_user")
def delete_user(user_id: str, actor=Depends(require_roles("admin")), db=Depends(get_db)):
    target_id = parse_object_id(user_id, "user id")
    target = db.users.find_one({"_id": target_id})
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target_id == actor["_id"]:
        raise HTTPException(status_code=400, detail="You cannot remove your own account")
    if target["role"] == "admin":
        raise HTTPException(status_code=400, detail="The admin account cannot be removed")
    in_use = (
        db.projects.count_documents({"$or": [{"manager_id": target_id}, {"developer_ids": target_id}]})
        or db.tasks.count_documents({"assignee_id": target_id})
        or db.comments.count_documents({"user_id": target_id})
    )
    if in_use:
        raise HTTPException(status_code=409, detail="Reassign this person's projects and tasks before removing the account")
    db.users.delete_one({"_id": target_id})

