"""Lost & Found report creation, image uploads, public safe browsing, and private signed media."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    enforce_user_rate_limit,
    get_client_ip,
    get_container,
    get_current_user,
    require_csrf,
)
from app.core.captcha import CaptchaVerificationError
from app.core.email import EmailDeliveryError
from app.core.security import sha256_hex, utcnow
from app.schemas.models import (
    FoundReportCreate,
    FoundReportUpdate,
    GuestFoundReportCreate,
    GuestFoundVerifyRequest,
    LostReportCreate,
    LostReportUpdate,
)
from app.services.policelink_service import PoliceLinkService
from app.services.report_service import ReportError, ReportService

router = APIRouter(prefix="/api/v1", tags=["reports"])


@router.post("/reports/lost", status_code=201)
def create_lost_report(
    payload: LostReportCreate,
    request: Request,
    actor: Actor = Depends(
        enforce_user_rate_limit("reports.create", limit=15, window_seconds=3600)
    ),
) -> dict:
    container = get_container(request)
    svc = ReportService(container)
    try:
        res = svc.create_lost_report(
            user_id=actor.user_id,
            role=actor.role,
            payload=payload,
            ip_address=get_client_ip(request),
            user_agent=request.headers.get("User-Agent"),
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    # Rule 3 (PoliceLink): every valid Lost Report gets a traceable police-routing record
    pl_res = PoliceLinkService(container).route_lost_report(
        lost_report_id=res["id"],
        lat=payload.latitude,
        lng=payload.longitude,
        city=payload.city_town or "Bengaluru",
        state=payload.state,
        district=payload.district,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        ip_address=get_client_ip(request),
    )
    res["police_routing"] = {
        "routing_ref": pl_res["routing_ref"],
        "status": pl_res["status"],
        "jurisdiction_name": pl_res["jurisdiction_name"],
        "transmission_mode": pl_res["transmission_mode"],
        "officially_acknowledged": pl_res["officially_acknowledged"],
    }

    # Phase 2 hook: run matching job automatically when service is available
    if hasattr(request.app.state, "on_report_changed"):
        res["matches_found"] = request.app.state.on_report_changed("lost", res["id"])
    return res


@router.post("/reports/found", status_code=201)
def create_found_report(
    payload: FoundReportCreate,
    request: Request,
    actor: Actor = Depends(
        enforce_user_rate_limit("reports.create", limit=15, window_seconds=3600)
    ),
) -> dict:
    container = get_container(request)
    svc = ReportService(container)
    try:
        res = svc.create_found_report(
            user_id=actor.user_id,
            role=actor.role,
            payload=payload,
            ip_address=get_client_ip(request),
            user_agent=request.headers.get("User-Agent"),
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if hasattr(request.app.state, "on_report_changed"):
        res["matches_found"] = request.app.state.on_report_changed("found", res["id"])
    return res


@router.post("/reports/{report_type}/{report_id}/images", status_code=201)
async def upload_report_image(
    report_type: str,
    report_id: str,
    request: Request,
    file: UploadFile = File(...),
    mask_sensitive_document: bool = Form(default=False),
    actor: Actor = Depends(
        enforce_user_rate_limit("reports.upload", limit=25, window_seconds=3600)
    ),
) -> dict:
    raw_bytes = await file.read(5 * 1024 * 1024 + 1024)
    svc = ReportService(get_container(request))
    try:
        res = svc.upload_image(
            report_type=report_type,
            report_id=report_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            raw_bytes=raw_bytes,
            mask_sensitive_document=mask_sensitive_document,
            ip_address=get_client_ip(request),
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if hasattr(request.app.state, "on_report_changed"):
        request.app.state.on_report_changed(report_type, report_id)
    return res


@router.get(
    "/reports/found/public",
    dependencies=[Depends(enforce_rate_limit("reports.public", 60, 60))],
)
def list_public_found(
    request: Request,
    category: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    area: str | None = Query(default=None, max_length=120),
    date_from: str | None = Query(default=None, max_length=40),
    date_to: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=30, ge=1, le=100),
) -> dict:
    raise HTTPException(
        status_code=403,
        detail=(
            "Found reports are private and cannot be browsed publicly. "
            "Submit a lost report to receive privacy-safe match leads."
        ),
    )


@router.get(
    "/reports/lost/public",
    dependencies=[Depends(enforce_rate_limit("reports.public", 60, 60))],
)
def list_public_lost(
    request: Request,
    category: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    area: str | None = Query(default=None, max_length=120),
    date_from: str | None = Query(default=None, max_length=40),
    date_to: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=30, ge=1, le=100),
) -> dict:
    raise HTTPException(
        status_code=403,
        detail=(
            "Public report catalogues are disabled for privacy. "
            "Sign in and use My Reports & My Matches."
        ),
    )


@router.get("/reports/mine", dependencies=[Depends(enforce_rate_limit("reports.mine", 60, 60))])
def list_my_reports(request: Request, actor: Actor = Depends(get_current_user)) -> dict:
    svc = ReportService(get_container(request))
    return svc.list_my_reports(actor.user_id)


@router.get(
    "/reports/lost/{report_id}",
    dependencies=[Depends(enforce_rate_limit("reports.detail", 60, 60))],
)
def get_lost_report(
    report_id: str, request: Request, actor: Actor = Depends(get_current_user)
) -> dict:
    svc = ReportService(get_container(request))
    try:
        return svc.get_lost_report_detail(report_id, actor.user_id, actor.role)
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/reports/found/{report_id}",
    dependencies=[Depends(enforce_rate_limit("reports.detail", 60, 60))],
)
def get_found_report(
    report_id: str, request: Request, actor: Actor = Depends(get_current_user)
) -> dict:
    svc = ReportService(get_container(request))
    try:
        return svc.get_found_report_detail(report_id, actor.user_id, actor.role)
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch(
    "/reports/lost/{report_id}",
    dependencies=[Depends(enforce_rate_limit("reports.edit", 30, 3600))],
)
def update_lost_report(
    report_id: str,
    payload: LostReportUpdate,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    svc = ReportService(get_container(request))
    try:
        res = svc.update_lost_report(
            report_id, actor.user_id, actor.role, payload, get_client_ip(request)
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if hasattr(request.app.state, "on_report_changed"):
        res["matches_found"] = request.app.state.on_report_changed("lost", report_id)
    return res


@router.patch(
    "/reports/found/{report_id}",
    dependencies=[Depends(enforce_rate_limit("reports.edit", 30, 3600))],
)
def update_found_report(
    report_id: str,
    payload: FoundReportUpdate,
    request: Request,
    actor: Actor = Depends(require_csrf),
) -> dict:
    svc = ReportService(get_container(request))
    try:
        res = svc.update_found_report(
            report_id, actor.user_id, actor.role, payload, get_client_ip(request)
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if hasattr(request.app.state, "on_report_changed"):
        res["matches_found"] = request.app.state.on_report_changed("found", report_id)
    return res


@router.get("/media/{image_id}", dependencies=[Depends(enforce_rate_limit("media.read", 120, 60))])
def fetch_private_media(
    image_id: str,
    request: Request,
    exp: int = Query(...),
    sig: str = Query(...),
    actor: Actor = Depends(get_current_user),
) -> Response:
    svc = ReportService(get_container(request))
    try:
        data, mime_type = svc.get_authorized_media(image_id, exp, sig, actor.user_id, actor.role)
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return Response(
        content=data, media_type=mime_type, headers={"X-Content-Type-Options": "nosniff"}
    )


@router.post(
    "/reports/found/guest",
    status_code=201,
    dependencies=[Depends(enforce_rate_limit("reports.guest_found", 10, 3600))],
)
def create_guest_found_report(payload: GuestFoundReportCreate, request: Request) -> dict:
    """Allow unauthenticated guests to report a found item privately with OTP contact verification."""
    container = get_container(request)
    ip_address = get_client_ip(request)
    try:
        container.captcha.verify(payload.captcha_token, ip_address)
    except CaptchaVerificationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    report_id = str(uuid.uuid4())
    reference_code = f"FND-G-{secrets.token_hex(4).upper()}"
    otp_code = "".join(str(secrets.randbelow(10)) for _ in range(6))
    now = utcnow()
    now_iso = now.isoformat()
    expires_iso = (now + timedelta(minutes=15)).isoformat()

    email_clean = payload.contact_email.strip().lower()
    email_enc = container.crypto.encrypt_column_text(
        email_clean, aad=f"guest_found:email:{report_id}"
    )
    email_hmac = container.crypto.blind_index(email_clean)

    phone_ct = phone_iv = phone_tag = None
    if payload.contact_phone and payload.contact_phone.strip():
        p_enc = container.crypto.encrypt_column_text(
            payload.contact_phone.strip(), aad=f"guest_found:phone:{report_id}"
        )
        phone_ct, phone_iv, phone_tag = p_enc.ciphertext, p_enc.iv, p_enc.auth_tag

    held_ct = held_iv = held_tag = None
    if payload.held_at_details and payload.held_at_details.strip():
        h_enc = container.crypto.encrypt_column_text(
            payload.held_at_details.strip(), aad=f"guest_found:held:{report_id}"
        )
        held_ct, held_iv, held_tag = h_enc.ciphertext, h_enc.iv, h_enc.auth_tag

    try:
        container.email.send_guest_found_otp(email_clean, otp_code, reference_code)
    except EmailDeliveryError as exc:
        raise HTTPException(
            status_code=503, detail="Verification email could not be sent. Please retry later."
        ) from exc

    container.db.execute(
        """
        INSERT INTO guest_found_reports (
            id, reference_code, category, description, color, brand, distinguishing_marks,
            found_at, latitude, longitude, approx_area_name, landmark, city, state, country,
            held_at_type, held_at_details_ciphertext, held_at_details_iv, held_at_details_tag,
            contact_email_ciphertext, contact_email_iv, contact_email_tag, contact_email_hmac,
            contact_phone_ciphertext, contact_phone_iv, contact_phone_tag,
            contact_otp_hash, contact_otp_attempts, contact_otp_expires_at,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 'pending_verification', ?, ?)
        """,
        (
            report_id,
            reference_code,
            payload.category,
            payload.description.strip(),
            payload.color,
            payload.brand,
            payload.distinguishing_marks,
            payload.found_at.isoformat(),
            payload.latitude,
            payload.longitude,
            payload.approx_area_name.strip(),
            payload.landmark,
            payload.city.strip(),
            payload.state.strip(),
            payload.country.strip(),
            payload.held_at_type,
            held_ct,
            held_iv,
            held_tag,
            email_enc.ciphertext,
            email_enc.iv,
            email_enc.auth_tag,
            email_hmac,
            phone_ct,
            phone_iv,
            phone_tag,
            sha256_hex(f"guest_found:{report_id}:{otp_code}"),
            expires_iso,
            now_iso,
            now_iso,
        ),
    )
    container.audit.log(
        action="report.guest_found.created",
        resource_type="guest_found_report",
        resource_id=report_id,
        actor_user_id=None,
        actor_role="guest",
        ip_address=ip_address,
        user_agent=request.headers.get("User-Agent"),
        metadata={"reference_code": reference_code, "category": payload.category},
    )
    resp: dict = {
        "id": report_id,
        "reference_code": reference_code,
        "status": "pending_verification",
        "message": (
            "Guest found report received privately. Enter the 6-digit code sent to your email "
            "to verify contact details."
        ),
    }
    if container.settings.expose_debug_tokens:
        resp["debug_guest_otp"] = otp_code
    return resp


@router.post(
    "/reports/found/guest/verify",
    dependencies=[Depends(enforce_rate_limit("reports.guest_verify", 15, 300))],
)
def verify_guest_found_report(payload: GuestFoundVerifyRequest, request: Request) -> dict:
    """Verify contact OTP for a guest found report and mark it submitted (strictly private)."""
    container = get_container(request)
    ref = payload.reference_code.strip().upper()
    row = container.db.fetchone(
        "SELECT * FROM guest_found_reports WHERE reference_code = ?",
        (ref,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="Guest found report not found.")
    if row["contact_verified_at"] is not None:
        return {
            "reference_code": ref,
            "verified": True,
            "status": row["status"],
            "message": "Contact already verified.",
        }
    if row["contact_otp_attempts"] >= 5:
        raise HTTPException(status_code=429, detail="Too many failed verification attempts.")
    if datetime.fromisoformat(row["contact_otp_expires_at"]) < utcnow():
        raise HTTPException(status_code=400, detail="Verification code has expired.")
    expected = sha256_hex(f"guest_found:{row['id']}:{payload.otp_code.strip()}")
    if not secrets.compare_digest(expected, row["contact_otp_hash"]):
        container.db.execute(
            "UPDATE guest_found_reports SET contact_otp_attempts = contact_otp_attempts + 1 WHERE id = ?",
            (row["id"],),
        )
        raise HTTPException(status_code=400, detail="Invalid verification code.")

    now_iso = utcnow().isoformat()
    container.db.execute(
        """
        UPDATE guest_found_reports
        SET contact_verified_at = ?, status = 'submitted', updated_at = ?
        WHERE id = ?
        """,
        (now_iso, now_iso, row["id"]),
    )
    # Promote verified guest found report into found_reports under a non-login system intake account
    # so it feeds into the matching engine without exposing guest contact details.
    guest_proxy = container.db.fetchone(
        "SELECT id FROM users WHERE email = ?", ("guest-intake@findit.internal",)
    )
    if guest_proxy:
        proxy_user_id = guest_proxy["id"]
    else:
        proxy_user_id = str(uuid.uuid4())
        container.db.execute(
            """
            INSERT INTO users (
                id, email, email_verified, password_hash, full_name, role,
                is_active, status, created_at, updated_at
            ) VALUES (?, ?, FALSE, ?, 'Guest Intake Service', 'user', FALSE, 'active', ?, ?)
            """,
            (
                proxy_user_id,
                "guest-intake@findit.internal",
                container.passwords.hash_password(secrets.token_urlsafe(32)),
                now_iso,
                now_iso,
            ),
        )
    promoted_found_id = str(uuid.uuid4())
    embed_vec = container.embeddings.embed_text(
        " ".join(
            p
            for p in [
                row["category"],
                row["description"],
                row.get("brand") or "",
                row.get("color") or "",
                row["approx_area_name"],
            ]
            if p
        )
    )
    import json as _json

    container.db.execute(
        """
        INSERT INTO found_reports (
            id, user_id, reference_code, category, public_summary, description, color, brand,
            distinguishing_marks, found_at, latitude, longitude, approx_area_name,
            state, district, city, city_town, landmark, location_category, item_condition,
            held_at_type, status, text_embedding, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)
        """,
        (
            promoted_found_id,
            proxy_user_id,
            ref,
            row["category"],
            f"Found {row['category']} near {row['approx_area_name']}",
            row["description"],
            row.get("color"),
            row.get("brand"),
            row.get("distinguishing_marks"),
            row["found_at"],
            row["latitude"],
            row["longitude"],
            row["approx_area_name"],
            row.get("state") or "Karnataka",
            row.get("district"),
            row.get("city") or "Bengaluru",
            row.get("city_town") or row.get("city") or "Bengaluru",
            row.get("landmark"),
            row.get("location_category") or "other",
            row.get("item_condition") or "unknown",
            row["held_at_type"],
            _json.dumps(embed_vec),
            now_iso,
            now_iso,
        ),
    )
    matches_found = 0
    if hasattr(request.app.state, "on_report_changed"):
        matches_found = request.app.state.on_report_changed("found", promoted_found_id)

    container.audit.log(
        action="report.guest_found.verified",
        resource_type="guest_found_report",
        resource_id=row["id"],
        actor_user_id=None,
        actor_role="guest",
        ip_address=get_client_ip(request),
        metadata={"reference_code": ref, "promoted_found_id": promoted_found_id},
    )
    return {
        "reference_code": ref,
        "verified": True,
        "status": "submitted",
        "found_report_id": promoted_found_id,
        "matches_found": matches_found,
        "message": (
            "Contact verified. Your found report is stored privately for authorised matching only."
        ),
    }


@router.post(
    "/reports/{report_type}/{report_id}/withdraw",
    dependencies=[Depends(enforce_rate_limit("reports.withdraw", 20, 3600))],
)
def withdraw_report(
    report_type: str,
    report_id: str,
    request: Request,
    reason: str = Query(default="User withdrew report", min_length=3, max_length=300),
    actor: Actor = Depends(require_csrf),
) -> dict:
    svc = ReportService(get_container(request))
    try:
        return svc.withdraw_report(
            report_type=report_type,
            report_id=report_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            reason=reason,
            ip_address=get_client_ip(request),
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/reports/{report_type}/{report_id}/add-info",
    dependencies=[Depends(enforce_rate_limit("reports.add_info", 30, 3600))],
)
def add_report_info(
    report_type: str,
    report_id: str,
    request: Request,
    additional_info: str = Query(..., min_length=3, max_length=500),
    actor: Actor = Depends(require_csrf),
) -> dict:
    svc = ReportService(get_container(request))
    try:
        res = svc.add_report_info(
            report_type=report_type,
            report_id=report_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            additional_info=additional_info,
            ip_address=get_client_ip(request),
        )
    except ReportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if hasattr(request.app.state, "on_report_changed"):
        res["matches_found"] = request.app.state.on_report_changed(report_type, report_id)
    return res
