"""Strict Pydantic v2 request/response schemas for FindIt."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ItemCategory = Literal["phone", "wallet", "keys", "bag", "documents", "jewelry", "pets", "other"]
ContactPreference = Literal["in_app_only", "opt_in_after_verify"]
HeldAtType = Literal["finder", "police_station", "security_desk", "dropoff_partner"]
ReportStatus = Literal[
    "open",
    "potential_match",
    "verification_pending",
    "verified",
    "handover_scheduled",
    "returned_closed",
    "expired",
    "disputed",
]


def _clean_text(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = " ".join(v.strip().split())
    return cleaned or None


# ============================================================================
# AUTH & PROFILE SCHEMAS
# ============================================================================
class SignupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=10, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=24)
    dpdp_consent: bool = Field(...)
    marketing_consent: bool = False
    captcha_token: str = Field(..., min_length=1, max_length=2048)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        e = v.strip().lower()
        if "@" not in e or "." not in e.split("@")[-1]:
            raise ValueError("Invalid email address.")
        return e

    @field_validator("dpdp_consent")
    @classmethod
    def require_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("DPDP/privacy consent is required to register.")
        return v


class VerifyEmailRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    otp_code: str = Field(..., min_length=6, max_length=12)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, max_length=10)
    captcha_token: str | None = Field(default=None, max_length=2048)


class PhoneOTPRequest(BaseModel):
    phone: str = Field(..., min_length=7, max_length=24)


class PhoneOTPVerifyRequest(BaseModel):
    otp_code: str = Field(..., min_length=6, max_length=12)


class TOTPVerifyRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=10)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=24)
    address: str | None = Field(default=None, max_length=300)
    marketing_consent: bool | None = None


# ============================================================================
# LOST & FOUND REPORT SCHEMAS
# ============================================================================
class PrivateProofDetails(BaseModel):
    wallpaper: str | None = Field(default=None, max_length=200)
    bag_contents: str | None = Field(default=None, max_length=400)
    scratches: str | None = Field(default=None, max_length=300)
    serial_last4: str | None = Field(default=None, max_length=16)
    engraved_text: str | None = Field(default=None, max_length=200)
    custom_facts: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("custom_facts")
    @classmethod
    def clean_facts(cls, v: list[str]) -> list[str]:
        return [f.strip()[:200] for f in v if f and f.strip()]


class LostReportCreate(BaseModel):
    category: ItemCategory
    title: str = Field(..., min_length=3, max_length=140)
    description: str = Field(..., min_length=10, max_length=2000)
    brand: str | None = Field(default=None, max_length=80)
    color: str | None = Field(default=None, max_length=60)
    size: str | None = Field(default=None, max_length=60)
    distinguishing_marks: str | None = Field(default=None, max_length=400)
    lost_at: datetime
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    search_radius_km: float = Field(default=10.0, gt=0.1, le=100.0)
    approx_area_name: str = Field(..., min_length=2, max_length=120)
    exact_address: str | None = Field(default=None, max_length=300)
    private_proof: PrivateProofDetails
    reward_amount: float | None = Field(default=None, ge=0.0, le=1_000_000.0)
    reward_currency: str = Field(default="INR", min_length=3, max_length=6)
    contact_preference: ContactPreference = "in_app_only"
    captcha_token: str = Field(..., min_length=1, max_length=2048)

    @field_validator("title", "description", "approx_area_name")
    @classmethod
    def trim_req(cls, v: str) -> str:
        return " ".join(v.strip().split())

    @field_validator("brand", "color", "size", "distinguishing_marks", "exact_address")
    @classmethod
    def trim_opt(cls, v: str | None) -> str | None:
        return _clean_text(v)


class LostReportUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, min_length=10, max_length=2000)
    brand: str | None = Field(default=None, max_length=80)
    color: str | None = Field(default=None, max_length=60)
    size: str | None = Field(default=None, max_length=60)
    distinguishing_marks: str | None = Field(default=None, max_length=400)
    search_radius_km: float | None = Field(default=None, gt=0.1, le=100.0)
    reward_amount: float | None = Field(default=None, ge=0.0, le=1_000_000.0)
    private_proof: PrivateProofDetails | None = None


class FoundReportCreate(BaseModel):
    category: ItemCategory
    description: str = Field(..., min_length=10, max_length=1500)
    color: str | None = Field(default=None, max_length=60)
    brand: str | None = Field(default=None, max_length=80)
    distinguishing_marks: str | None = Field(default=None, max_length=300)
    found_at: datetime
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    approx_area_name: str = Field(..., min_length=2, max_length=120)
    held_at_type: HeldAtType
    held_at_details: str | None = Field(default=None, max_length=300)
    inspection_notes: str | None = Field(default=None, max_length=500)
    captcha_token: str = Field(..., min_length=1, max_length=2048)

    @field_validator("description", "approx_area_name")
    @classmethod
    def trim_req(cls, v: str) -> str:
        return " ".join(v.strip().split())

    @field_validator(
        "color", "brand", "distinguishing_marks", "held_at_details", "inspection_notes"
    )
    @classmethod
    def trim_opt(cls, v: str | None) -> str | None:
        return _clean_text(v)


class FoundReportUpdate(BaseModel):
    description: str | None = Field(default=None, min_length=10, max_length=1500)
    color: str | None = Field(default=None, max_length=60)
    brand: str | None = Field(default=None, max_length=80)
    held_at_type: HeldAtType | None = None
    held_at_details: str | None = Field(default=None, max_length=300)
    inspection_notes: str | None = Field(default=None, max_length=500)


# ============================================================================
# CLAIMS, VERIFICATION, CHAT, HANDOVER & ADMIN SCHEMAS
# ============================================================================
class ClaimStartRequest(BaseModel):
    match_id: str = Field(..., min_length=8, max_length=64)
    captcha_token: str = Field(..., min_length=1, max_length=2048)


class ClaimAnswerItem(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=64)
    answer: str = Field(..., min_length=1, max_length=400)


class ClaimVerifySubmitRequest(BaseModel):
    answers: list[ClaimAnswerItem] = Field(..., min_length=1, max_length=8)


class FinderConfirmRequest(BaseModel):
    confirm: bool
    note: str | None = Field(default=None, max_length=300)


class ChatMessageCreate(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)


class ContactOptInRequest(BaseModel):
    opt_in: bool


class HandoverGenerateRequest(BaseModel):
    recommended_spot: str = Field(..., min_length=3, max_length=200)


class HandoverConfirmRequest(BaseModel):
    code: str = Field(..., pattern=r"^\d{6}$")


class RatingCreateRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: str | None = Field(default=None, max_length=400)


class FlagCreateRequest(BaseModel):
    target_type: Literal["lost_report", "found_report", "claim", "user", "chat_message", "image"]
    target_id: str = Field(..., min_length=8, max_length=64)
    reason: str = Field(..., min_length=5, max_length=500)


class AdminUserActionRequest(BaseModel):
    status: Literal["active", "suspended"]
    reason: str = Field(..., min_length=5, max_length=300)


class AdminMergeReportsRequest(BaseModel):
    report_type: Literal["lost", "found"]
    primary_id: str
    duplicate_id: str
    reason: str = Field(..., min_length=5, max_length=300)


class AdminMatchOverrideRequest(BaseModel):
    action: Literal["manual_confirmed", "manual_rejected"]
    reason: str = Field(..., min_length=5, max_length=300)


class AdminFlagResolveRequest(BaseModel):
    status: Literal["reviewing", "resolved_action", "dismissed"]
    resolution_note: str = Field(..., min_length=3, max_length=400)
