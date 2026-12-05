from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.helpers import now
from app.schemas import LoginRequest, RegisterRequest
from app.serialize import user_out
from app.utils.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter()


def token_response(user) -> dict:
    return {
        "access_token": create_access_token(user["_id"]),
        "token_type": "bearer",
        "user": user_out(user),
    }


@router.post("/register", status_code=201, summary="Register", operation_id="register")
def register(payload: RegisterRequest, db=Depends(get_db)):
    user = {
        "name": payload.name,
        "email": payload.email,
        "password_hash": hash_password(payload.password),
        "role": "developer",
        "created_at": now(),
    }
    try:
        result = db.users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="An account with that email already exists")
    user["_id"] = result.inserted_id
    return token_response(user)


@router.post("/login", summary="Login", operation_id="login")
def login(payload: LoginRequest, db=Depends(get_db)):
    user = db.users.find_one({"email": payload.email})
    if user is None or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return token_response(user)


@router.get("/me", summary="Get current user", operation_id="auth_me")
def me(user=Depends(get_current_user)):
    return user_out(user)

