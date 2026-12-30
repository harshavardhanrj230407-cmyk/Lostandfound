"""Step 2 tests: police role, hospital/airport venues, password reset, guest found reports, i18n."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.security import utcnow


def _signup_and_verify(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "Step Two User",
            "dpdp_consent": True,
            "captcha_token": "dev-captcha-token",
        },
    )
    assert s.status_code == 201, s.text
    otp = s.json()["debug_email_otp"]
    v = client.post("/api/v1/auth/verify-email", json={"email": email, "otp_code": otp})
    assert v.status_code == 200, v.text
    return s.json()["user_id"]


def test_police_role_allowed_in_users_schema(app_ctx) -> None:
    _, _, container = app_ctx
    uid = str(uuid.uuid4())
    now = utcnow().isoformat()
    container.db.execute(
        """
        INSERT INTO users (
            id, email, email_verified, password_hash, full_name, role,
            preferred_language, status, created_at, updated_at
        ) VALUES (?, ?, TRUE, 'hash', 'Officer Example', 'police', 'kn', 'active', ?, ?)
        """,
        (uid, "officer@example.test", now, now),
    )
    row = container.db.fetchone("SELECT role, preferred_language FROM users WHERE id = ?", (uid,))
    assert row is not None
    assert row["role"] == "police"
    assert row["preferred_language"] == "kn"


def test_password_reset_flow_and_no_enumeration(app_ctx) -> None:
    _, client, container = app_ctx
    email = "reset_user@example.test"
    old_pw = "OldStrongPass!2026"
    new_pw = "NewStrongPass!2026"
    _signup_and_verify(client, email, old_pw)

    # Non-existent account returns identical generic message without debug token
    missing = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.test"})
    assert missing.status_code == 200
    assert "debug_reset_token" not in missing.json()

    # Existing account returns same message + dev debug token
    req = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert req.status_code == 200
    assert req.json()["message"] == missing.json()["message"]
    token = req.json()["debug_reset_token"]

    # Login before reset succeeds and issues a refresh token
    login_before = client.post("/api/v1/auth/login", json={"email": email, "password": old_pw})
    assert login_before.status_code == 200

    # Reset password succeeds
    reset = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": new_pw}
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["reset"] is True

    # Token cannot be reused
    reuse = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": "AnotherPass!2026"}
    )
    assert reuse.status_code == 400

    # Old password no longer works; new password works
    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": old_pw}).status_code
        == 401
    )
    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": new_pw}).status_code
        == 200
    )

    # Expired token rejected
    req2 = client.post("/api/v1/auth/forgot-password", json={"email": email})
    expired_token = req2.json()["debug_reset_token"]
    past_iso = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    container.db.execute("UPDATE password_reset_tokens SET expires_at = ?", (past_iso,))
    expired_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": expired_token, "new_password": "ThirdStrongPass!2026"},
    )
    assert expired_res.status_code == 400


def test_language_preference_update(app_ctx) -> None:
    _, client, _ = app_ctx
    email = "i18n_user@example.test"
    _signup_and_verify(client, email, "LangStrongPass!2026")
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "LangStrongPass!2026"}
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    res = client.patch(
        "/api/v1/auth/language",
        json={"preferred_language": "hi"},
        headers={"X-CSRF-Token": csrf},
    )
    assert res.status_code == 200, res.text
    assert res.json()["preferred_language"] == "hi"

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["preferred_language"] == "hi"

    bad = client.patch(
        "/api/v1/auth/language",
        json={"preferred_language": "fr"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad.status_code == 422


def test_hospital_and_airport_venue_types_accepted(app_ctx) -> None:
    _, client, _ = app_ctx
    email = "venue_m2@example.test"
    _signup_and_verify(client, email, "VenuePass!2026")
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "VenuePass!2026"})
    csrf = login.json()["csrf_token"]

    for vtype, name in [
        ("hospital", "City General Hospital"),
        ("airport", "Kempegowda International Airport Desk"),
    ]:
        res = client.post(
            "/api/v1/venues/register",
            json={
                "legal_name": name,
                "venue_type": vtype,
                "address": "MG Road, Bengaluru",
                "locality_id": "blr-mg-road",
                "latitude": 12.9756,
                "longitude": 77.6066,
                "official_email": f"desk@{vtype}.example.test",
                "captcha_token": "dev-captcha-token",
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert res.status_code == 201, res.text
        assert res.json()["verification_status"] == "submitted"


def test_guest_found_report_encrypted_and_private(app_ctx) -> None:
    _, client, container = app_ctx
    contact_email = "guest_finder_secret@example.test"
    create = client.post(
        "/api/v1/reports/found/guest",
        json={
            "contact_email": contact_email,
            "contact_phone": "+919800001234",
            "category": "wallet",
            "description": "Found a brown leather wallet near metro exit.",
            "color": "brown",
            "found_at": utcnow().isoformat(),
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "landmark": "Jayanagar Metro",
            "held_at_type": "finder",
            "held_at_details": "Kept safely at home desk",
            "captcha_token": "dev-captcha-token",
        },
    )
    assert create.status_code == 201, create.text
    ref = create.json()["reference_code"]
    otp = create.json()["debug_guest_otp"]

    # Contact email & phone are NOT plaintext in the database
    raw_row = container.db.fetchone(
        "SELECT * FROM guest_found_reports WHERE reference_code = ?", (ref,)
    )
    assert raw_row is not None
    assert contact_email.encode() not in raw_row["contact_email_ciphertext"]
    assert b"9800001234" not in raw_row["contact_phone_ciphertext"]

    # Wrong OTP fails
    bad = client.post(
        "/api/v1/reports/found/guest/verify",
        json={"reference_code": ref, "otp_code": "000000" if otp != "000000" else "999999"},
    )
    assert bad.status_code == 400

    # Valid OTP verifies and transitions to submitted
    ok = client.post(
        "/api/v1/reports/found/guest/verify",
        json={"reference_code": ref, "otp_code": otp},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["verified"] is True
    assert ok.json()["status"] == "submitted"

    # Rule 2: guest found report never appears in public lost search
    pub = client.get("/api/v1/reports/lost/public?q=brown")
    assert pub.status_code == 200
    assert ref not in pub.text
