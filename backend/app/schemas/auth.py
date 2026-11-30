from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.domain.validators import is_valid_gstin, normalize_mobile, password_problems
from app.schemas.common import AREA_UNITS, LANGUAGES, ORM, Str80, Str120, Str200

BUSINESS_TYPES = {
    "trader", "wholesaler", "retailer", "processor", "exporter", "fpo", "institution", "hotel_restaurant",
    "individual", "other",
}


class _PasswordPair(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def _passwords(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        email = getattr(self, "email", None)
        name = getattr(self, "full_name", None) or getattr(self, "contact_person", None)
        problems = password_problems(self.password, email=email, name=name)
        if problems:
            raise ValueError("Password is not strong enough: " + " ".join(problems))
        return self


class _Common(_PasswordPair):
    email: EmailStr
    mobile: str
    accept_terms: bool

    @field_validator("email")
    @classmethod
    def _email_lower(cls, v: str) -> str:
        return v.lower()

    @field_validator("mobile")
    @classmethod
    def _mobile(cls, v: str) -> str:
        return normalize_mobile(v)

    @field_validator("accept_terms")
    @classmethod
    def _terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the terms and privacy policy")
        return v


class FarmerRegister(_Common):
    full_name: Str120
    state: Str80
    district: Str80
    village: Str120
    preferred_language: str = "en"
    farm_name: Str120 | None = None
    farm_area: float | None = Field(default=None, gt=0, le=100000)
    farm_area_unit: str | None = None
    main_crops: list[Str80] = Field(default_factory=list, max_length=20)
    farming_experience_years: int | None = Field(default=None, ge=0, le=90)

    @field_validator("preferred_language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in LANGUAGES:
            raise ValueError("Language must be en, mr or hi")
        return v

    @field_validator("farm_area_unit")
    @classmethod
    def _unit(cls, v: str | None) -> str | None:
        if v is not None and v not in AREA_UNITS:
            raise ValueError("Area unit must be acre, hectare or guntha")
        return v


class BuyerRegister(_Common):
    business_name: Str200
    contact_person: Str120
    business_type: str
    business_location: Str200
    state: Str80 | None = None
    district: Str80 | None = None
    preferred_commodities: list[Str80] = Field(default_factory=list, max_length=30)
    preferred_language: str = "en"
    gstin: str | None = None
    business_registration_number: str | None = Field(default=None, max_length=80)
    business_address: str | None = Field(default=None, max_length=1000)

    @field_validator("business_type")
    @classmethod
    def _btype(cls, v: str) -> str:
        if v not in BUSINESS_TYPES:
            raise ValueError("Unsupported business type")
        return v

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not is_valid_gstin(v):
            raise ValueError("GSTIN is not valid (format or checksum)")
        return v

    @field_validator("preferred_language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in LANGUAGES:
            raise ValueError("Language must be en, mr or hi")
        return v


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255, description="Email or verified mobile number")
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class TokenOnly(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class EmailOnly(BaseModel):
    email: EmailStr


class ResetPassword(_PasswordPair):
    token: str = Field(min_length=10, max_length=200)


class ChangePassword(_PasswordPair):
    current_password: str = Field(min_length=1, max_length=128)


class DeleteAccount(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm: Literal["DELETE"]


class FarmerProfileOut(ORM):
    state: str
    district: str
    village: str
    farming_experience_years: int | None
    main_crops: list[str]
    onboarding_completed: bool
    initial_farm_name: str | None = None
    initial_farm_area: float | None = None
    initial_farm_area_unit: str | None = None


class BuyerProfileOut(ORM):
    business_name: str
    contact_person: str
    business_type: str
    business_location: str
    state: str | None
    district: str | None
    business_address: str | None
    gstin: str | None
    business_registration_number: str | None
    preferred_commodities: list[str]
    verification_status: str
    verified_at: datetime | None


class UserOut(ORM):
    id: int
    email: str
    mobile: str
    mobile_verified: bool
    role: str
    full_name: str
    preferred_language: str
    email_verified: bool
    notification_preferences: dict
    created_at: datetime
    deletion_requested_at: datetime | None = None
    farmer_profile: FarmerProfileOut | None = None
    buyer_profile: BuyerProfileOut | None = None


class ProfileUpdate(BaseModel):
    full_name: Str120 | None = None
    mobile: str | None = None
    preferred_language: str | None = None
    notification_preferences: dict[str, bool] | None = None
    # farmer
    state: Str80 | None = None
    district: Str80 | None = None
    village: Str120 | None = None
    farming_experience_years: int | None = Field(default=None, ge=0, le=90)
    main_crops: list[Str80] | None = None
    onboarding_completed: bool | None = None

    @field_validator("mobile")
    @classmethod
    def _mobile(cls, v: str | None) -> str | None:
        return None if v is None else normalize_mobile(v)

    @field_validator("preferred_language")
    @classmethod
    def _lang(cls, v: str | None) -> str | None:
        if v is not None and v not in LANGUAGES:
            raise ValueError("Language must be en, mr or hi")
        return v

    @field_validator("notification_preferences")
    @classmethod
    def _prefs(cls, v: dict | None) -> dict | None:
        allowed = {"email_reminders", "email_marketplace", "in_app"}
        if v is not None and not set(v) <= allowed:
            raise ValueError(f"Allowed notification preferences: {', '.join(sorted(allowed))}")
        return v


class BuyerProfileUpdate(BaseModel):
    business_name: Str200 | None = None
    contact_person: Str120 | None = None
    business_type: str | None = None
    business_location: Str200 | None = None
    state: Str80 | None = None
    district: Str80 | None = None
    business_address: str | None = Field(default=None, max_length=1000)
    preferred_commodities: list[Str80] | None = None

    @field_validator("business_type")
    @classmethod
    def _btype(cls, v: str | None) -> str | None:
        if v is not None and v not in BUSINESS_TYPES:
            raise ValueError("Unsupported business type")
        return v


class AuthResponse(BaseModel):
    user: UserOut
    access_token_expires_at: datetime
    csrf_token: str


class RegisterResponse(BaseModel):
    message: str
    email_sent: bool
    user_id: int
