"""Priority 4 tests: PoliceLink jurisdiction management, delivery alerts, and event emails."""

from __future__ import annotations

import pyotp

from app.core.security import utcnow


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "P4 User",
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


def test_policelink_jurisdiction_management_and_alerts(app_ctx) -> None:
    _, client, container = app_ctx
    _uid, user_csrf, user_tok = _signup_verify_login(client, "user_p4@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "adm_p4@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    # Regular user cannot create jurisdiction
    assert (
        client.post(
            "/api/v1/police/jurisdictions",
            json={
                "name": "Mysuru Demo Desk",
                "station_code": "MYS-DEMO-01",
                "city": "Mysuru",
                "latitude": 12.2958,
                "longitude": 76.6394,
                "contact_email": "mysuru@example.test",
            },
            headers={"Authorization": f"Bearer {user_tok}", "X-CSRF-Token": user_csrf},
        ).status_code
        == 403
    )

    # MFA-verified admin creates jurisdiction in Mysuru
    created = client.post(
        "/api/v1/police/jurisdictions",
        json={
            "name": "Mysuru Demo Desk",
            "station_code": "MYS-DEMO-01",
            "city": "Mysuru",
            "latitude": 12.2958,
            "longitude": 76.6394,
            "contact_email": "mysuru@example.test",
        },
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert created.status_code == 201, created.text
    assert created.json()["station_code"] == "MYS-DEMO-01"

    # Delivery failure alerts endpoint returns failed/queued rows
    lost = client.post(
        "/api/v1/reports/lost",
        json={
            "category": "wallet",
            "title": "Black wallet lost",
            "description": "Black wallet lost near Jayanagar.",
            "lost_at": utcnow().isoformat(),
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "private_proof": {"serial_last4": "7788"},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {user_tok}", "X-CSRF-Token": user_csrf},
    ).json()
    container.db.execute(
        "UPDATE police_routings SET status = 'delivery_failed' WHERE lost_report_id = ?",
        (lost["id"],),
    )

    alerts = client.get(
        "/api/v1/police/routings/alerts",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert alerts.status_code == 200, alerts.text
    assert any(a["lost_report_id"] == lost["id"] for a in alerts.json()["alerts"])


def test_event_email_respects_preferences(app_ctx, monkeypatch) -> None:
    _, client, container = app_ctx
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        container.email,
        "send_event_notice",
        lambda recipient, subject, body: sent.append((recipient, subject, body)),
    )

    owner_id, owner_csrf, owner_tok = _signup_verify_login(client, "ev_owner@example.test")
    _finder_id, finder_csrf, finder_tok = _signup_verify_login(client, "ev_finder@example.test")
    now_iso = utcnow().isoformat()

    # Default preferences -> email_match_leads is enabled
    client.post(
        "/api/v1/reports/lost",
        json={
            "category": "wallet",
            "title": "Black Wildcraft leather wallet",
            "description": "Black Wildcraft leather wallet lost near Jayanagar metro.",
            "brand": "Wildcraft",
            "color": "Black",
            "lost_at": now_iso,
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "private_proof": {"serial_last4": "9090", "custom_facts": ["Hidden secret"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    client.post(
        "/api/v1/reports/found",
        json={
            "category": "wallet",
            "description": "Black Wildcraft leather wallet found near Jayanagar metro.",
            "brand": "Wildcraft",
            "color": "Black",
            "found_at": now_iso,
            "latitude": 12.9251,
            "longitude": 77.5939,
            "approx_area_name": "Jayanagar",
            "held_at_type": "security_desk",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    )
    assert any(r[0] == "ev_owner@example.test" for r in sent)
    assert all("Hidden secret" not in r[2] for r in sent)

    # Opt-out suppresses future match lead emails
    sent.clear()
    client.put(
        "/api/v1/notifications/preferences",
        json={
            "email_match_leads": False,
            "email_claims": True,
            "email_handover": True,
            "web_push_enabled": False,
        },
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    from app.services.matching import MatchingEngine

    MatchingEngine(container)._notify_blind(
        user_id=owner_id,
        kind="potential_match",
        title="Test",
        body="Should not email",
        link_path="/matches",
    )
    assert sent == []
