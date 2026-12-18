"""Pydantic request and response schemas for authentication and health."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: int
    store_id: Optional[int] = None
    store_name: Optional[str] = None
    owner_name: Optional[str] = None
    username: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthStatusResponse(BaseModel):
    needs_setup: bool
    authenticated: bool
    allow_self_registration: bool = True
    impersonating: bool = False
    impersonated_store_name: Optional[str] = None
    user: Optional[UserOut] = None
    csrf_token: str


class SetupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class RegisterRequest(BaseModel):
    store_name: str = Field(..., min_length=2, max_length=120)
    owner_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    owner_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    store_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    email: Optional[str] = Field(default=None, min_length=3, max_length=254)
    current_password: Optional[str] = Field(default=None, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)


class ForgotPasswordResponse(BaseModel):
    message: str
    cooldown_seconds: int = 60


class VerifyResetOtpRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    otp: str = Field(..., min_length=6, max_length=6)


class VerifyResetOtpResponse(BaseModel):
    verified: bool
    reset_token: str


class ResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    reset_token: Optional[str] = Field(default=None, max_length=256)
    otp: Optional[str] = Field(default=None, min_length=6, max_length=6)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class ResetPasswordResponse(BaseModel):
    status: str
    message: str


class StaffCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=32)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class StaffStatusUpdateRequest(BaseModel):
    is_active: bool


class StaffMemberOut(BaseModel):
    id: int
    owner_name: Optional[str] = None
    username: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    database: str
    ai_provider: str
    notification_provider: str
    timestamp: datetime
