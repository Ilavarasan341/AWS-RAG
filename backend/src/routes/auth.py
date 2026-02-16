from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import SessionLocal
from src.models import User
from src.dependencies.auth import (
    authenticate_user, 
    create_access_token,
)

router = APIRouter(prefix="/auth", tags=["authentication"])

# Pydantic model for JSON request
class LoginRequest(BaseModel):
    username: str
    password: str

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/login")
def login(
    login_data: LoginRequest,  # Accept JSON instead of form data
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, login_data.username, login_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    
    token_data = {
        "sub": str(user.id), 
        "email": user.email, 
        "role": user.role
    }
    access_token = create_access_token(token_data)
    
    return {
            "user": {
            "access_token": access_token,
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role
        }
    }