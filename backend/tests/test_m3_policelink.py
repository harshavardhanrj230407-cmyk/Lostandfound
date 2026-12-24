"""Step 3 tests: PoliceLink mandatory routing, jurisdiction isolation, MFA, honest fallback."""

from __future__ import annotations

import pyotp

from app.core.security import utcnow


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "PoliceLink Test User",
            "dpdp_consent": True,
            "captcha_token": "dev-captcha-token",
        },
    )
    assert s.status_code == 201, s.text
    otp = s.json()["debug_email_otp"]
    v = client.post("/api/v1/auth/verify-email", json={"email": email, "otp_code": otp})
    assert v.status_code == 200, v.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return s.json()["user_id"], login.json()["csrf_token"], login.json()["access_token"]


def _enable_mfa_and_login(client, container, email: str, password: str, token: str, csrf: str):
    setup = client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {token}", "X-CSRF-Token": csrf},
    )
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    code = pyotp.TOTP(secret).now()
    en = client.post(
        "/api/v1/auth/mfa/enable",
        json={"code": code},
        headers={"Authorization": f"Bearer {token}", "X-CSRF-Token": csrf},
    )
    assert en.status_code == 200, en.text
    return en.json()["access_token"]


def _create_lost_report(client, token: str, csrf: str, lat: float, lng: float, area: str):
    res = client.post(
        "/api/v1/reports/lost",
        json={
            "category": "wallet",
            "title": f"Lost black wallet near {area}",
            "description": f"Black leather wallet lost near {area} metro station.",
            "color": "black",
            "lost_at": utcnow().isoformat(),
            "latitude": lat,
            "longitude": lng,
            "approx_area_name": area,
            "private_proof": {"serial_last4": "4321", "custom_facts": ["Blue metro card"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {token}", "X-CSRF-Token": csrf},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_lost_report_auto_routes_to_nearest_jurisdiction_honestly(app_ctx) -> None:
    _, client, _ = app_ctx
    _, csrf, token = _signup_verify_login(client, "owner_pl@example.test")

    # Jayanagar coordinates -> Jayanagar Demo Police Desk
    jay = _create_lost_report(client, token, csrf, 12.925, 77.5938, "Jayanagar")
    assert "police_routing" in jay
    pr = jay["police_routing"]
    assert pr["routing_ref"].startswith("PL-JAY-")
    assert pr["transmission_mode"] == "manual_fallback"
    assert pr["status"] == "pending_manual_submission"
    assert pr["officially_acknowledged"] is False

    # Owner can view their report's PoliceLink routing
    detail = client.get(
        f"/api/v1/reports/lost/{jay['id']}/police-routing",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["routing_ref"] == pr["routing_ref"]
    assert len(detail.json()["events"]) == 1

    # Indiranagar coordinates -> Indiranagar Demo Police Desk
    ind = _create_lost_report(client, token, csrf, 12.9784, 77.6408, "Indiranagar")
    assert ind["police_routing"]["routing_ref"].startswith("PL-IND-")

    # Normal user denied PoliceLink officer queue
    denied = client.get(
        "/api/v1/police/routings",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert denied.status_code == 403

    # Another normal user denied owner's routing (IDOR protection)
    _, _, other_token = _signup_verify_login(client, "stranger_pl@example.test")
    idor = client.get(
        f"/api/v1/reports/lost/{jay['id']}/police-routing",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert idor.status_code == 403


def test_police_mfa_and_jurisdiction_isolation_and_ack(app_ctx) -> None:
    _, client, container = app_ctx
    owner_id, owner_csrf, owner_token = _signup_verify_login(client, "citizen_pl@example.test")
    jay = _create_lost_report(client, owner_token, owner_csrf, 12.925, 77.5938, "Jayanagar")
    ind = _create_lost_report(client, owner_token, owner_csrf, 12.9784, 77.6408, "Indiranagar")

    # Create police officer user (assigned to Jayanagar only)
    off_id, _off_csrf, _off_tok_no_mfa = _signup_verify_login(client, "officer_jay@example.test")
    container.db.execute("UPDATE users SET role = 'police' WHERE id = ?", (off_id,))

    # Admin user with MFA assigns officer to Jayanagar jurisdiction
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "adm_pl@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa_tok = _enable_mfa_and_login(
        client, container, "adm_pl@example.test", "StrongPass!2026", adm_tok, adm_csrf
    )
    assign = client.post(
        "/api/v1/police/officers",
        json={
            "user_id": off_id,
            "jurisdiction_id": "blr-jayanagar-ps",
            "badge_ref": "DEMO-BADGE-01",
        },
        headers={"Authorization": f"Bearer {adm_mfa_tok}", "X-CSRF-Token": adm_csrf},
    )
    assert assign.status_code == 201, assign.text

    # Re-login officer without MFA -> denied
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": "officer_jay@example.test", "password": "StrongPass!2026"},
    )
    assert relogin.json()["requires_mfa_enrollment"] is True
    off_no_mfa = relogin.json()["access_token"]
    assert (
        client.get(
            "/api/v1/police/routings",
            headers={"Authorization": f"Bearer {off_no_mfa}"},
        ).status_code
        == 403
    )

    # Enable MFA for officer -> scoped to Jayanagar only
    off_mfa_tok = _enable_mfa_and_login(
        client,
        container,
        "officer_jay@example.test",
        "StrongPass!2026",
        off_no_mfa,
        relogin.json()["csrf_token"],
    )
    listed = client.get(
        "/api/v1/police/routings",
        headers={"Authorization": f"Bearer {off_mfa_tok}"},
    )
    assert listed.status_code == 200, listed.text
    refs = [r["routing_ref"] for r in listed.json()["routings"]]
    assert jay["police_routing"]["routing_ref"] in refs
    assert ind["police_routing"]["routing_ref"] not in refs

    jay_row = container.db.fetchone(
        "SELECT id FROM police_routings WHERE lost_report_id = ?", (jay["id"],)
    )
    ind_row = container.db.fetchone(
        "SELECT id FROM police_routings WHERE lost_report_id = ?", (ind["id"],)
    )
    assert jay_row and ind_row

    # Cross-jurisdiction access denied
    cross = client.get(
        f"/api/v1/police/routings/{ind_row['id']}",
        headers={"Authorization": f"Bearer {off_mfa_tok}"},
    )
    assert cross.status_code == 403

    # Retry stays manual_fallback honestly
    retry = client.post(
        f"/api/v1/police/routings/{jay_row['id']}/retry",
        headers={
            "Authorization": f"Bearer {off_mfa_tok}",
            "X-CSRF-Token": relogin.json()["csrf_token"],
        },
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["delivery_attempts"] == 1
    assert retry.json()["officially_acknowledged"] is False

    # Officer acknowledges with official case ref -> owner notified
    ack = client.post(
        f"/api/v1/police/routings/{jay_row['id']}/status",
        json={
            "status": "acknowledged",
            "note": "Received and logged at desk.",
            "official_case_ref": "DEMO-NCR-2026-001",
        },
        headers={
            "Authorization": f"Bearer {off_mfa_tok}",
            "X-CSRF-Token": relogin.json()["csrf_token"],
        },
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["officially_acknowledged"] is True
    assert ack.json()["official_case_ref"] == "DEMO-NCR-2026-001"

    notif = container.db.fetchone(
        "SELECT kind FROM notifications WHERE user_id = ? AND kind = 'police_routing'",
        (owner_id,),
    )
    assert notif is not None
