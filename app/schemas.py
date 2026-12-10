"""Pydantic schemas: request validation and response serialization."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import UserRole

USERNAME_PATTERN = r"^[a-zA-Z0-9_.-]+$"


class UserBase(BaseModel):
    """Fields shared by create and full-update requests."""

    username: str = Field(..., min_length=3, max_length=50, pattern=USERNAME_PATTERN, examples=["jdoe"])
    email: EmailStr = Field(..., examples=["jdoe@example.com"])
    first_name: str = Field(..., min_length=1, max_length=100, examples=["John"])
    last_name: str = Field(..., min_length=1, max_length=100, examples=["Doe"])
    role: UserRole = Field(default=UserRole.user, examples=["user"])
    active: bool = Field(default=True, examples=[True])

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        """Usernames are case-insensitive: store them in lowercase."""
        return value.lower()

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_names(cls, value: str) -> str:
        """Trim spaces and reject blank names."""
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class UserCreate(UserBase):
    """Body for POST /users."""

    model_config = ConfigDict(extra="forbid")


class UserUpdate(UserBase):
    """Body for PUT /users/{id}: replaces every editable field."""

    model_config = ConfigDict(extra="forbid")


class UserPatch(BaseModel):
    """Body for PATCH /users/{id}: only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid")

    username: Optional[str] = Field(None, min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    email: Optional[EmailStr] = None
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    role: Optional[UserRole] = None
    active: Optional[bool] = None

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: Optional[str]) -> Optional[str]:
        return value.lower() if value is not None else value

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_names(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class UserRead(BaseModel):
    """User as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    first_name: str
    last_name: str
    role: UserRole
    active: bool
    created_at: datetime
    updated_at: datetime


class UserList(BaseModel):
    """Paginated list of users."""

    total: int
    skip: int
    limit: int
    items: list[UserRead]


class ErrorResponse(BaseModel):
    """Error body used by every non-validation error."""

    detail: str
