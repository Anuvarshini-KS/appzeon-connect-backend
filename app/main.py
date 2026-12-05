import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import CORS_ORIGINS
from app.database import check_database, ensure_indexes
from app.routes import activity, auth, comments, dashboard, mentions, notifications, projects, tasks, users
from app.seed import seed_if_empty

logger = logging.getLogger("appzeon")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_indexes()
    if os.getenv("SEED", "1") != "0":
        seed_if_empty()
    yield


app = FastAPI(title="Appzeon Connect API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(comments.router, prefix="/api/comments", tags=["comments"])
app.include_router(activity.router, prefix="/api/activity", tags=["activity"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["dashboard"])
app.include_router(mentions.router, prefix="/api/mentions", tags=["mentions"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": "Invalid request", "errors": exc.errors()})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/api/health")
def health():
    connected, error = check_database()
    if not connected:
        return JSONResponse(status_code=503, content={"status": "degraded", "database": error})
    return {"status": "ok", "database": "connected"}
