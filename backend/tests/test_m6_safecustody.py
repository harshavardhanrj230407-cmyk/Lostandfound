"""Step 6 tests: SafeCustody centre discovery, honest deposit declaration, and confirmation."""

from __future__ import annotations

import pyotp

from app.core.security import utcnow


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "Custody User",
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


def test_safecustody_honest_declaration_and_confirmation(app_ctx) -> None:
    _, client, container = app_ctx
    finder_id, finder_csrf, finder_tok = _signup_verify_login(client, "finder_sc@example.test")
    _stranger_id, stranger_csrf, stranger_tok = _signup_verify_login(
        client, "stranger_sc@example.test"
    )
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "admin_sc@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    # Centre discovery works publicly
    centres = client.get("/api/v1/custody/centres?city=Bengaluru")
    assert centres.status_code == 200
    assert len(centres.json()["centres"]) >= 1

    found = client.post(
        "/api/v1/reports/found",
        json={
            "category": "keys",
            "description": "Set of bike keys found near Jayanagar metro.",
            "color": "silver",
            "found_at": utcnow().isoformat(),
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "held_at_type": "security_desk",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    ).json()

    # Rule 5: Finder declaration is NEVER officially confirmed automatically
    decl = client.post(
        "/api/v1/custody/deposits",
        json={
            "found_report_id": found["id"],
            "centre_name": "Jayanagar Metro Station Customer Care Counter",
            "centre_type": "transit_station",
            "locality": "Jayanagar",
            "receipt_ref": "RCP-DEMO-101",
            "notes": "Left at concourse desk.",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    )
    assert decl.status_code == 201, decl.text
    cid = decl.json()["id"]
    assert decl.json()["status"] == "declared"
    assert decl.json()["officially_confirmed"] is False

    # Normal user / finder cannot self-confirm custody
    assert (
        client.post(
            f"/api/v1/custody/deposits/{cid}/confirm",
            json={"status": "acknowledged", "note": "Trying to self-confirm"},
            headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
        ).status_code
        == 403
    )

    # Stranger cannot view custody record (IDOR protection)
    assert (
        client.get(
            f"/api/v1/custody/deposits/{cid}",
            headers={"Authorization": f"Bearer {stranger_tok}"},
        ).status_code
        == 403
    )

    # MFA-verified admin confirms receipt -> officially_confirmed becomes True
    conf = client.post(
        f"/api/v1/custody/deposits/{cid}/confirm",
        json={
            "status": "acknowledged",
            "note": "Counter staff signed physical receipt.",
            "receipt_ref": "RCP-DEMO-101-SIGNED",
        },
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "acknowledged"
    assert conf.json()["officially_confirmed"] is True

    # Finder sees timeline with both events
    detail = client.get(
        f"/api/v1/custody/deposits/{cid}",
        headers={"Authorization": f"Bearer {finder_tok}"},
    )
    assert detail.status_code == 200
    assert len(detail.json()["events"]) == 2
    assert finder_id and stranger_csrf
