from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.helpers import clean_company_email, clean_email, parse_day


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str
    password: str = Field(min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        return cleaned

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return clean_company_email(value)


class LoginRequest(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return clean_email(value)


class UserCreate(RegisterRequest):
    role: str


class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        return cleaned


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        return cleaned


class ProjectWrite(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=4000)
    status: str = "active"
    manager_id: str
    developer_ids: list[str] = []
    start_date: str
    end_date: str

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        return cleaned

    @field_validator("start_date", "end_date")
    @classmethod
    def check_day(cls, value: str) -> str:
        return parse_day(value)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = Field(default=None, max_length=4000)
    status: Optional[str] = None
    manager_id: Optional[str] = None
    developer_ids: Optional[list[str]] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class TaskWrite(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    project_id: str
    assignee_id: Optional[str] = None
    assignee_ids: Optional[list[str]] = None
    priority: str = "medium"
    status: str = "pending"
    start_date: str
    due_date: str

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Title must be at least 2 characters")
        return cleaned

    @field_validator("start_date", "due_date")
    @classmethod
    def check_day(cls, value: str) -> str:
        return parse_day(value)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)
    project_id: Optional[str] = None
    assignee_id: Optional[str] = None
    assignee_ids: Optional[list[str]] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None


class ChecklistToggle(BaseModel):
    done: Optional[bool] = None


class CommentCreate(BaseModel):
    task_id: str
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment cannot be empty")
        return cleaned
