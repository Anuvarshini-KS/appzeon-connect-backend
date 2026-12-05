# Appzeon Connect — Backend

FastAPI API with **role-based access control** for Admin, Project Manager, and Developer.

## Stack

- FastAPI, PyMongo, JWT, bcrypt, Pydantic
- pytest

## Setup

```powershell
cd ..
copy .env.example .env
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Root `.env`: `MONGODB_URI`, `MONGODB_DB`, `SECRET_KEY`, `CORS_ORIGINS`, `SEED`

## Run

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Swagger: http://localhost:8000/docs

## User roles and permissions (backend enforced)

### Admin
| Capability | Enforced by |
| --- | --- |
| Register / manage users | `POST/PATCH/DELETE /api/users` — admin only; assignable roles = PM, Developer |
| Create / edit / delete projects | `POST/PATCH/DELETE /api/projects` — admin only |
| Assign project managers | `manager_id` on project create/update |
| View all projects and tasks | empty scope for admin |
| Team / project statistics | `GET /api/dashboard` |

### Project Manager
| Capability | Enforced by |
| --- | --- |
| View assigned projects | `project_scope` → `manager_id == self` |
| Create and assign tasks to developers | `can_manage_tasks`; assignees must be project developers |
| Set priorities and deadlines | task create/update |
| Monitor progress / review completed work | project tasks + can set `completed` |
| Add comments | comments on visible tasks |

### Developer
| Capability | Enforced by |
| --- | --- |
| View assigned tasks | `task_scope` by assignee; others → **404** |
| Update task status | `PATCH` status only |
| Add comments / progress | comments + checklist toggle |
| Submit for review | may set `in_review`; **cannot** set `completed` / hold statuses |
| Personal statistics | dashboard scoped to own tasks |

Hiding frontend buttons alone does **not** grant access — every route checks role and ownership.

## Main APIs

Auth, users, projects, tasks, checklist, comments, mentions, notifications, activity, dashboard, health.  
Protected routes need `Authorization: Bearer <token>`.

## Demo accounts

Password: `Password123` — `admin@`, `manager@`, `meera@`, `sharavanan@`, `hasu@`, `priya@`, `rohith@appzeon.dev`

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Database schema

See **[../SCHEMA.md](../SCHEMA.md)** for all MongoDB collections, fields, and indexes.

## Related

- Frontend README: [../frontend/README.md](../frontend/README.md)
- Root overview: [../README.md](../README.md)
