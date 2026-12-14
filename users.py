from auth import get_current_user
from database import get_db
from fastapi import APIRouter, Depends, HTTPException, status
from models import User
from schemas import PasswordChange, UserResponse, UserUpdate
from security import get_password_hash, verify_password
from sqlalchemy.orm import Session

router = APIRouter(prefix="/users", tags=["Users & Account Management"])


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    current_user_email: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == current_user_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


@router.put("/me", response_model=UserResponse)
def update_user_profile(
    user_update: UserUpdate,
    current_user_email: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == current_user_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user_update.username is not None:
        existing_username = (
            db.query(User)
            .filter(User.username == user_update.username, User.user_id != user.user_id)
            .first()
        )
        if existing_username:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username is already taken",
            )
        user.username = user_update.username

    if user_update.email is not None and user_update.email != user.email:
        existing_email = (
            db.query(User)
            .filter(User.email == user_update.email, User.user_id != user.user_id)
            .first()
        )
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email is already registered",
            )
        user.email = user_update.email
        user.is_verified = False

    db.commit()
    db.refresh(user)
    return user


@router.put("/me/password")
def change_password(
    body: PasswordChange,
    current_user_email: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == current_user_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    user.hashed_password = get_password_hash(body.new_password)
    db.commit()
    return {"message": "Password updated successfully"}