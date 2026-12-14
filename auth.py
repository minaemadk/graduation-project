from datetime import datetime, timezone

from database import get_db
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from models import User
from pydantic import BaseModel
from schemas import (
    OTPActionResponse,
    ResendOTPRequest,
    UserCreate,
    UserResponse,
    VerifyOTPRequest,
)
from security import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    generate_otp,
    get_otp_expiry,
    get_password_hash,
    is_otp_expired,
    send_otp_email,
    verify_password,
)
from sqlalchemy.orm import Session

router = APIRouter(prefix="/auth", tags=["Authentication & Verification"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str | None = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    return email


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    existing_email = db.query(User).filter(User.email == user_in.email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already registered",
        )

    existing_username = db.query(User).filter(User.username == user_in.username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username is already taken",
        )

    otp_code = generate_otp(6)
    otp_expires = get_otp_expiry()

    new_user = User(
        username=user_in.username,
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        is_verified=False,
        otp_code=otp_code,
        otp_expires_at=otp_expires,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    send_otp_email(to_email=new_user.email, otp_code=otp_code, username=new_user.username)
    return new_user


@router.post("/verify-otp", response_model=OTPActionResponse)
def verify_otp(payload: VerifyOTPRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with this email was not found",
        )

    if user.is_verified:
        return OTPActionResponse(
            message="Account is already verified",
            email=user.email,
            is_verified=True,
        )

    if is_otp_expired(user.otp_expires_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP code has expired. Please request a new one",
        )

    if not user.otp_code or user.otp_code != payload.otp.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP code",
        )

    user.is_verified = True
    user.otp_code = None
    user.otp_expires_at = None
    db.commit()

    return OTPActionResponse(
        message="Email verified successfully. You can now log in",
        email=user.email,
        is_verified=True,
    )


@router.post("/resend-otp", response_model=OTPActionResponse)
def resend_otp(payload: ResendOTPRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with this email was not found",
        )

    if user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is already verified",
        )

    new_otp = generate_otp(6)
    user.otp_code = new_otp
    user.otp_expires_at = get_otp_expiry()
    db.commit()

    send_otp_email(to_email=user.email, otp_code=new_otp, username=user.username)

    return OTPActionResponse(
        message="A new OTP code has been sent to your email",
        email=user.email,
        is_verified=False,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email is not verified. Please verify your OTP before logging in",
        )

    access_token = create_access_token(
        data={
            "sub": user.email,
            "user_id": user.user_id,
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return TokenResponse(access_token=access_token)