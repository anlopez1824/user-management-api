"""REST endpoints for the /users resource."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app import crud, schemas
from app.database import get_db
from app.models import UserRole

router = APIRouter(prefix="/users", tags=["users"])

NOT_FOUND = {404: {"model": schemas.ErrorResponse, "description": "User not found"}}
CONFLICT = {409: {"model": schemas.ErrorResponse, "description": "Username or email already exists"}}


def _not_found(exc: crud.UserNotFoundError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


def _conflict(exc: crud.UserConflictError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post(
    "",
    response_model=schemas.UserRead,
    status_code=status.HTTP_201_CREATED,
    responses=CONFLICT,
    summary="Create a user",
)
def create_user(payload: schemas.UserCreate, response: Response, db: Session = Depends(get_db)):
    """Create a new user. `username` and `email` must be unique."""
    try:
        user = crud.create_user(db, payload)
    except crud.UserConflictError as exc:
        raise _conflict(exc) from exc
    response.headers["Location"] = f"/users/{user.id}"
    return user


@router.get("", response_model=schemas.UserList, summary="List users")
def list_users(
    skip: int = Query(0, ge=0, description="Number of users to skip"),
    limit: int = Query(50, ge=1, le=100, description="Maximum users to return (1-100)"),
    role: Optional[UserRole] = Query(None, description="Filter by role"),
    active: Optional[bool] = Query(None, description="Filter by active flag"),
    db: Session = Depends(get_db),
):
    """List users with pagination and optional filters by `role` and `active`."""
    total, items = crud.list_users(db, skip=skip, limit=limit, role=role, active=active)
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/{user_id}", response_model=schemas.UserRead, responses=NOT_FOUND, summary="Get a user")
def get_user(user_id: int, db: Session = Depends(get_db)):
    """Return a single user by id."""
    try:
        return crud.get_user(db, user_id)
    except crud.UserNotFoundError as exc:
        raise _not_found(exc) from exc


@router.put(
    "/{user_id}",
    response_model=schemas.UserRead,
    responses={**NOT_FOUND, **CONFLICT},
    summary="Replace a user",
)
def replace_user(user_id: int, payload: schemas.UserUpdate, db: Session = Depends(get_db)):
    """Replace every editable field of a user (full update)."""
    try:
        return crud.update_user(db, user_id, payload, partial=False)
    except crud.UserNotFoundError as exc:
        raise _not_found(exc) from exc
    except crud.UserConflictError as exc:
        raise _conflict(exc) from exc


@router.patch(
    "/{user_id}",
    response_model=schemas.UserRead,
    responses={**NOT_FOUND, **CONFLICT},
    summary="Partially update a user",
)
def patch_user(user_id: int, payload: schemas.UserPatch, db: Session = Depends(get_db)):
    """Change only the fields sent in the body."""
    try:
        return crud.update_user(db, user_id, payload, partial=True)
    except crud.UserNotFoundError as exc:
        raise _not_found(exc) from exc
    except crud.UserConflictError as exc:
        raise _conflict(exc) from exc


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=NOT_FOUND,
    summary="Delete a user",
)
def delete_user(user_id: int, db: Session = Depends(get_db)):
    """Delete a user permanently."""
    try:
        crud.delete_user(db, user_id)
    except crud.UserNotFoundError as exc:
        raise _not_found(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
