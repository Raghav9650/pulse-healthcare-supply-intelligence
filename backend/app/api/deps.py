"""API dependencies: DB session and current user from headers."""
from fastapi import Depends, Request, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db, SessionLocal


def get_current_user(request: Request) -> dict:
    """Extract identity from headers for RBAC-aware views and audit logging."""
    user_id = request.headers.get("X-User-Id")
    user_role = request.headers.get("X-User-Role")
    if not user_id or not user_role:
        # Default demo identity so UI can operate without headers in early dev
        user_id = user_id or "user_pharma_1"
        user_role = user_role or "pharmacist"
    return {"id": user_id, "role": user_role}


def get_db_session(db: Session = Depends(get_db)):
    return db


def get_current_user_dep(request: Request) -> dict:
    return get_current_user(request)
