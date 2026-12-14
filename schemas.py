from datetime import date, datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DocumentCreate(BaseModel):
    document_type: str
    document_number: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    image_path: str | None = None
    dob: date | None = None
    issue_date: date | None = None
    exp_date: date | None = None
    street_address: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    sex: str | None = None
    eye_color: str | None = None
    hair_color: str | None = None
    weight: str | None = None
    height: str | None = None


class DocumentResponse(DocumentCreate):
    document_id: int
    user_id: int | None = None
    status: str = "Processing"
    error_code: str | None = None
    error_message: str | None = None
    ai_result: str | None = None

    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)


class UserResponse(BaseModel):
    user_id: int
    username: str
    email: EmailStr
    is_verified: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    username: Optional[str] = Field(default=None, min_length=3, max_length=100)
    email: Optional[EmailStr] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., min_length=4, max_length=10)


class ResendOTPRequest(BaseModel):
    email: EmailStr


class OTPActionResponse(BaseModel):
    message: str
    email: EmailStr
    is_verified: bool | None = None


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    details: dict[str, Any] | None = None