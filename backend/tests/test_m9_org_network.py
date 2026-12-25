"""Step 9 tests: organisation & recovery network analytics and RBAC."""

from __future__ import annotations

import pyotp


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "Network User",
            "dpdp_consent": True,
            "captcha_token": "dev-captcha-token",
        },
    )
    assert s.status_code == 201, s.text
    otp = s.json()["debug_email_otp"]
    client.post("/api/v1/auth/verify-email", json={"email": email, "otp_code": otp})
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return s.json()["user_id"], login.json()["csrf_token"], login.json()["access_token"]


def _enable_mfa(client, token: str, csrf: str) -> str:
    setup = client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {token}", "X-CSRF-Token": csrf},
    )
    code = pyotp.TOTP(setup.json()["secret"]).now()
    en = client.post(
        "/api/v1/auth/mfa/enable",
        json={"code": code},
        headers={"Authorization": f"Bearer {token}", "X-CSRF-Token": csrf},
    )
    assert en.status_code == 200, en.text
    return en.json()["access_token"]


def test_venue_analytics_and_network_overview_rbac(app_ctx) -> None:
    _, client, container = app_ctx
    _owner_id, owner_csrf, owner_tok = _signup_verify_login(client, "vowner_m9@example.test")
    _stranger_id, _, stranger_tok = _signup_verify_login(client, "stranger_m9@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "admin_m9@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    reg = client.post(
        "/api/v1/venues/register",
        json={
            "legal_name": "Metro Hub Hospital",
            "venue_type": "hospital",
            "address": "MG Road, Bengaluru",
            "locality_id": "blr-mg-road",
            "latitude": 12.9756,
            "longitude": 77.6066,
            "official_email": "desk@hospital.example.test",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    assert reg.status_code == 201, reg.text
    venue_id = reg.json()["id"]

    # Stranger blocked from venue analytics (IDOR protection)
    assert (
        client.get(
            f"/api/v1/venues/{venue_id}/analytics",
            headers={"Authorization": f"Bearer {stranger_tok}"},
        ).status_code
        == 403
    )

    # Owner and MFA-verified admin allowed
    own_res = client.get(
        f"/api/v1/venues/{venue_id}/analytics",
        headers={"Authorization": f"Bearer {owner_tok}"},
    )
    assert own_res.status_code == 200, own_res.text
    assert own_res.json()["venue_type"] == "hospital"
    assert own_res.json()["inventory_total"] == 0

    adm_res = client.get(
        f"/api/v1/venues/{venue_id}/analytics",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert adm_res.status_code == 200

    # Regular user denied network overview; admin allowed
    assert (
        client.get(
            "/api/v1/admin/network/overview",
            headers={"Authorization": f"Bearer {owner_tok}"},
        ).status_code
        == 403
    )
    ov = client.get(
        "/api/v1/admin/network/overview",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert ov.status_code == 200, ov.text
    assert ov.json()["active_police_jurisdictions"] >= 1
    assert ov.json()["venues_by_status"].get("submitted", 0) >= 1
