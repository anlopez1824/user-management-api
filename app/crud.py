"""Data-access layer: all database queries live here, not in the routers."""
import logging
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas

logger = logging.getLogger(__name__)


class UserNotFoundError(Exception):
    """Raised when a user id does not exist."""


class UserConflictError(Exception):
    """Raised when a username or email is already taken."""


def _check_unique(db: Session, username: Optional[str], email: Optional[str], exclude_id: Optional[int] = None) -> None:
    """Fail fast with a clear message if username/email already exist."""
    conditions = []
    if username is not None:
        conditions.append(models.User.username == username)
    if email is not None:
        conditions.append(func.lower(models.User.email) == email.lower())
    if not conditions:
        return
    query = select(models.User).where(or_(*conditions))
    if exclude_id is not None:
        query = query.where(models.User.id != exclude_id)
    existing = db.scalars(query).first()
    if existing is None:
        return
    field = "username" if username is not None and existing.username == username else "email"
    raise UserConflictError(f"A user with this {field} already exists")


def _commit(db: Session) -> None:
    """Commit, turning a race-condition unique violation into a conflict."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError("Username or email already exists") from exc


def get_user(db: Session, user_id: int) -> models.User:
    user = db.get(models.User, user_id)
    if user is None:
        raise UserNotFoundError(f"User {user_id} not found")
    return user


def list_users(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    role: Optional[models.UserRole] = None,
    active: Optional[bool] = None,
) -> tuple[int, list[models.User]]:
    """Return (total matching rows, one page of users ordered by id)."""
    query = select(models.User)
    if role is not None:
        query = query.where(models.User.role == role)
    if active is not None:
        query = query.where(models.User.active == active)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = list(db.scalars(query.order_by(models.User.id).offset(skip).limit(limit)))
    return total, items


def create_user(db: Session, data: schemas.UserCreate) -> models.User:
    _check_unique(db, data.username, data.email)
    now = models.utcnow()
    user = models.User(**data.model_dump(), created_at=now, updated_at=now)
    db.add(user)
    _commit(db)
    db.refresh(user)
    logger.info("User created id=%s username=%s", user.id, user.username)
    return user


def update_user(db: Session, user_id: int, data: schemas.UserUpdate | schemas.UserPatch, partial: bool) -> models.User:
    user = get_user(db, user_id)
    changes = data.model_dump(exclude_unset=partial)
    if not changes:
        return user
    _check_unique(db, changes.get("username"), changes.get("email"), exclude_id=user_id)
    for field, value in changes.items():
        setattr(user, field, value)
    _commit(db)
    db.refresh(user)
    logger.info("User updated id=%s fields=%s", user.id, sorted(changes))
    return user


def delete_user(db: Session, user_id: int) -> None:
    user = get_user(db, user_id)
    db.delete(user)
    db.commit()
    logger.info("User deleted id=%s", user_id)
