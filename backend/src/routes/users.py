from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from src.dependencies.auth import get_db, require_admin
from src.schemas.auth import UserResponse
from src.models.models import User

router = APIRouter(prefix="/users", tags=["users"])

@router.get("/", response_model=List[UserResponse])
def get_all_users(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    """
    Get all users (admin only)
    """
    users = db.query(User).all()
    return users