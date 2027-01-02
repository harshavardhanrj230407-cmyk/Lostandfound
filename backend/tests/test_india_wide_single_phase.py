from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pyotp
from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def _make_admin(client, container, email: str = "super.india@example.com") -> dict:
    pw = "TestPassword123!"
    user = register_and_login(client, email, password=pw, full_name="Super Admin")
    user_id = user["user"]["id"]
    container.db.execute("UPDATE users SET role = 'superadmin' WHERE id = ?", (user_id,))
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    mfa = client.post(
        "/api/v1/auth/mfa/setup",
        headers={"X-CSRF-Token": csrf},
    )
    assert mfa.status_code == 200
    secret = mfa.json()["secret"]
    code = pyotp.TOTP(secret).now()
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    enr = client.post(
        "/api/v1/auth/mfa/enable",
        headers={"X-CSRF-Token": csrf},
        json={"code": code},
    )
    assert enr.status_code == 200
    relogin = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "password": pw, "totp_code": pyotp.TOTP(secret).now()},
    )
    assert relogin.status_code == 200
    return {
        **user,
        "headers": {"X-CSRF-Token": relogin.json()["csrf_token"]},
    }


def test_india_locations_and_unserved_policelink_routing(app_ctx) -> None:
    _, client, _ = app_ctx
    states_res = client.get("/api/v1/locations/states")
    assert states_res.status_code == 200
    assert states_res.json()["state_count"] == 36
    assert states_res.json()["district_count"] >= 750

    dist_res = client.get("/api/v1/locations/districts?state=Maharashtra")
    assert dist_res.status_code == 200
    assert dist_res.json()["allow_manual"] is True
    assert any(d["name"] == "Pune" for d in dist_res.json()["districts"])

    cats_res = client.get("/api/v1/locations/categories")
    assert cats_res.status_code == 200
    cat_ids = {c["id"] for c in cats_res.json()["categories"]}
    assert {"airport", "railway_station", "metro_station", "hospital", "school", "other"} <= cat_ids

    # Report in Pune, Maharashtra (no verified Pune station seeded) -> must NOT cross-state route to Bengaluru
    owner = register_and_login(client, "pune.user@example.com")
    lost = client.post(
        "/api/v1/reports/lost",
        headers=owner["headers"],
        json={
            "category": "wallet",
            "title": "Brown leather wallet in Pune",
            "description": "Lost near Pune railway station platform 2",
            "lost_at": (datetime.now(UTC) - timedelta(hours=2)).isoformat(),
            "latitude": 18.5289,
            "longitude": 73.8744,
            "approx_area_name": "Pune Junction",
            "state": "Maharashtra",
            "district": "Pune",
            "city_town": "Pune",
            "location_category": "railway_station",
            "private_proof": {"custom_facts": ["Metro card inside"]},
            "captcha_token": "dev-captcha-token",
        },
    )
    assert lost.status_code == 201, lost.text
    routing = lost.json()["police_routing"]
    assert routing["status"] == "queued"
    assert "Unserved" in routing["jurisdiction_name"]
    assert routing["officially_acknowledged"] is False


def test_sessions_password_change_deactivation_and_admin_provisioning(app_ctx) -> None:
    app, client, container = app_ctx
    admin_client = TestClient(app)
    admin = _make_admin(admin_client, container)
    user_pw = "TestPassword123!"
    user = register_and_login(client, "lifecycle.user@example.com", password=user_pw)

    # Non-admin cannot provision police or custody accounts
    forbid = client.post(
        "/api/v1/admin/users/provision",
        headers=user["headers"],
        json={
            "email": "fake.cop@example.com",
            "full_name": "Fake Cop",
            "role": "police",
            "temporary_password": "StrongTempPassword123!",
            "state": "Karnataka",
            "district": "Bengaluru Urban",
            "station_id": "blr-jayanagar-ps",
        },
    )
    assert forbid.status_code == 403

    # Admin provisions custody_officer + police officer
    cust = admin_client.post(
        "/api/v1/admin/users/provision",
        headers=admin["headers"],
        json={
            "email": "custody.officer@example.com",
            "full_name": "Custody Officer One",
            "role": "custody_officer",
            "temporary_password": "CustodyOfficerPass123!",
            "state": "Karnataka",
            "district": "Bengaluru Urban",
            "station_id": "blr-central-ps",
        },
    )
    assert cust.status_code == 201, cust.text
    assert cust.json()["requires_mfa_enrollment"] is True

    # Re-login as regular user, inspect sessions and login history, change password, deactivate/reactivate
    user_email = user["user"]["email"]
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": user_email, "password": user_pw},
    )
    sessions = client.get("/api/v1/auth/sessions").json()["sessions"]
    assert len(sessions) >= 1
    sess_id = sessions[0]["id"]
    history = client.get("/api/v1/auth/login-history").json()["events"]
    assert len(history) >= 1

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    rev = client.delete(f"/api/v1/auth/sessions/{sess_id}", headers={"X-CSRF-Token": csrf})
    assert rev.status_code == 200
    assert rev.json()["revoked"] is True

    # Re-authenticate after session revocation
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": user_email, "password": user_pw},
    )

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    ch = client.post(
        "/api/v1/auth/change-password",
        headers={"X-CSRF-Token": csrf},
        params={"current_password": user_pw, "new_password": "NewStrongPassword987!"},
    )
    assert ch.status_code == 200

    # Deactivate and reactivate
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": user_email, "password": "NewStrongPassword987!"},
    )
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    deact = client.post(
        "/api/v1/auth/deactivate",
        headers={"X-CSRF-Token": csrf},
        params={"password": "NewStrongPassword987!"},
    )
    assert deact.status_code == 200

    blocked = client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": user_email, "password": "NewStrongPassword987!"},
    )
    assert blocked.status_code == 403

    react = client.post(
        "/api/v1/auth/reactivate",
        headers={"X-CSRF-Token": csrf},
        params={"email": user_email, "password": "NewStrongPassword987!"},
    )
    assert react.status_code == 200


def test_guest_found_feeds_matching_and_withdraw_add_info(app_ctx) -> None:
    _, client, container = app_ctx
    object.__setattr__(container.settings, "require_admin_approval", False)
    owner = register_and_login(client, "guest.match.owner@example.com")
    now = datetime.now(UTC)

    lost = client.post(
        "/api/v1/reports/lost",
        headers=owner["headers"],
        json={
            "category": "phone",
            "title": "Blue Samsung Galaxy phone",
            "description": "Blue Samsung Galaxy phone lost near Indiranagar metro station",
            "brand": "Samsung",
            "color": "Blue",
            "lost_at": (now - timedelta(hours=3)).isoformat(),
            "latitude": 12.9784,
            "longitude": 77.6408,
            "approx_area_name": "Indiranagar",
            "private_proof": {"serial_last4": "4321"},
            "captcha_token": "dev-captcha-token",
        },
    )
    assert lost.status_code == 201
    lost_id = lost.json()["id"]

    # Add info to lost report
    add_info = client.post(
        f"/api/v1/reports/lost/{lost_id}/add-info",
        headers=owner["headers"],
        params={"additional_info": "Has a cracked tempered glass protector"},
    )
    assert add_info.status_code == 200

    # Guest submits found report -> verified OTP -> promotes and triggers matching!
    gf = client.post(
        "/api/v1/reports/found/guest",
        json={
            "contact_email": "kind.stranger@example.test",
            "category": "phone",
            "description": "Found a blue Samsung Galaxy phone near Indiranagar metro exit",
            "brand": "Samsung",
            "color": "Blue",
            "found_at": (now - timedelta(hours=1)).isoformat(),
            "latitude": 12.9785,
            "longitude": 77.6409,
            "approx_area_name": "Indiranagar",
            "held_at_type": "finder",
            "captcha_token": "dev-captcha-token",
        },
    )
    assert gf.status_code == 201
    verify = client.post(
        "/api/v1/reports/found/guest/verify",
        json={
            "reference_code": gf.json()["reference_code"],
            "otp_code": gf.json()["debug_guest_otp"],
        },
    )
    assert verify.status_code == 200
    assert verify.json()["matches_found"] >= 1

    # Withdraw lost report
    wd = client.post(
        f"/api/v1/reports/lost/{lost_id}/withdraw",
        headers=owner["headers"],
        params={"reason": "Found by family member"},
    )
    assert wd.status_code == 200
    assert wd.json()["status"] == "expired"


def test_policelink_webhook_delivery_and_failure_alerts(app_ctx) -> None:
    app, client, container = app_ctx
    admin_client = TestClient(app)
    admin = _make_admin(admin_client, container, email="pl.webhook.admin@example.com")
    now_iso = datetime.now(UTC).isoformat()
    container.db.execute(
        """
        INSERT INTO police_jurisdictions (
            id, name, station_code, city, district, state, country,
            latitude, longitude, radius_km, contact_email, api_mode, webhook_url,
            verified, is_active, created_at, updated_at
        ) VALUES ('tn-chennai-ps', 'Chennai Central PS', 'TN-CHE-01', 'Chennai', 'Chennai',
                  'Tamil Nadu', 'India', 13.0827, 80.2707, 15.0, 'chennai.ps@example.test',
                  'webhook_api', 'https://police-webhook.example.test/intake', TRUE, TRUE, ?, ?)
        """,
        (now_iso, now_iso),
    )

    owner = register_and_login(client, "chennai.owner@example.com")
    lost = client.post(
        "/api/v1/reports/lost",
        headers=owner["headers"],
        json={
            "category": "bag",
            "title": "Grey laptop bag",
            "description": "Grey laptop bag lost at Chennai Central railway concourse",
            "lost_at": (datetime.now(UTC) - timedelta(hours=2)).isoformat(),
            "latitude": 13.0827,
            "longitude": 80.2707,
            "approx_area_name": "Chennai Central",
            "state": "Tamil Nadu",
            "district": "Chennai",
            "city_town": "Chennai",
            "private_proof": {"custom_facts": ["Dell charger inside"]},
            "captcha_token": "dev-captcha-token",
        },
    )
    assert lost.status_code == 201
    routing_id = client.get(
        f"/api/v1/reports/lost/{lost.json()['id']}/police-routing",
        headers=owner["headers"],
    ).json()["id"]

    class _Resp:
        def __init__(self, status_code: int, text: str) -> None:
            self.status_code = status_code
            self.text = text

    with patch("httpx.post", return_value=_Resp(503, "Service Unavailable")):
        fail_res = admin_client.post(
            f"/api/v1/police/routings/{routing_id}/deliver",
            headers=admin["headers"],
        )
        assert fail_res.status_code == 200
        assert fail_res.json()["status"] == "delivery_failed"
        assert fail_res.json()["delivery_attempts"] == 1

    with patch("httpx.post", return_value=_Resp(202, "Accepted")):
        ok_res = admin_client.post(
            f"/api/v1/police/routings/{routing_id}/deliver",
            headers=admin["headers"],
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["status"] == "transmitted"
        assert ok_res.json()["routing_stage"] == "awaiting_acknowledgement"
        assert ok_res.json()["delivery_attempts"] == 2


def test_postgres_rls_non_owner_role(app_ctx) -> None:
    """Verify PostgreSQL RLS blocks unauthorized reads under a non-owner role."""
    _, _, container = app_ctx
    if not container.db.is_postgres:
        return
    with container.db.transaction() as tx:
        tx.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'findit_nonowner_test') THEN
                    CREATE ROLE findit_nonowner_test NOLOGIN NOBYPASSRLS;
                END IF;
            END $$;
            """
        )
        tx.execute("GRANT SELECT, INSERT ON audit_logs TO findit_nonowner_test")
        tx.execute(
            "GRANT SELECT ON lost_reports, private_proofs, chat_threads, chat_messages, custody_records TO findit_nonowner_test"
        )
        tx.execute("SET LOCAL ROLE findit_nonowner_test")
        tx.execute("SELECT set_config('app.current_user_role', 'user', TRUE)")
        tx.execute(
            "SELECT set_config('app.current_user_id', '00000000-0000-0000-0000-000000000001', TRUE)"
        )
        audits = tx.fetchone("SELECT id FROM audit_logs LIMIT 1")
        proofs = tx.fetchone("SELECT id FROM private_proofs LIMIT 1")
        assert audits is None
        assert proofs is None


def test_custody_officer_confirm_and_transfer(app_ctx) -> None:
    app, client, container = app_ctx
    admin_client = TestClient(app)
    admin = _make_admin(admin_client, container, email="custody.admin@example.com")

    # Provision custody_officer
    prov = admin_client.post(
        "/api/v1/admin/users/provision",
        headers=admin["headers"],
        json={
            "email": "officer.custody@example.com",
            "full_name": "Custody Officer Two",
            "role": "custody_officer",
            "temporary_password": "CustodyPassWord123!",
            "state": "Karnataka",
            "district": "Bengaluru Urban",
            "station_id": "blr-central-ps",
        },
    )
    assert prov.status_code == 201

    # Custody officer logs in & enables MFA
    officer_client = TestClient(app)
    csrf = officer_client.get("/api/v1/auth/csrf").json()["csrf_token"]
    officer_client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": "officer.custody@example.com", "password": "CustodyPassWord123!"},
    )
    csrf = officer_client.get("/api/v1/auth/csrf").json()["csrf_token"]
    mfa = officer_client.post("/api/v1/auth/mfa/setup", headers={"X-CSRF-Token": csrf}).json()
    secret = mfa["secret"]
    csrf = officer_client.get("/api/v1/auth/csrf").json()["csrf_token"]
    officer_client.post(
        "/api/v1/auth/mfa/enable",
        headers={"X-CSRF-Token": csrf},
        json={"code": pyotp.TOTP(secret).now()},
    )
    csrf = officer_client.get("/api/v1/auth/csrf").json()["csrf_token"]
    login_ok = officer_client.post(
        "/api/v1/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={
            "email": "officer.custody@example.com",
            "password": "CustodyPassWord123!",
            "totp_code": pyotp.TOTP(secret).now(),
        },
    )
    officer_headers = {"X-CSRF-Token": login_ok.json()["csrf_token"]}

    # Finder creates found report & declares deposit
    finder = register_and_login(client, "finder.custody@example.com")
    f_res = client.post(
        "/api/v1/reports/found",
        headers=finder["headers"],
        json={
            "category": "wallet",
            "description": "Black wallet found near Majestic bus stand",
            "found_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            "latitude": 12.9767,
            "longitude": 77.5713,
            "approx_area_name": "Majestic",
            "held_at_type": "police_station",
            "captcha_token": "dev-captcha-token",
        },
    )
    assert f_res.status_code == 201
    dep = client.post(
        "/api/v1/custody/deposits",
        headers=finder["headers"],
        json={
            "found_report_id": f_res.json()["id"],
            "centre_name": "Majestic Collection Desk",
            "centre_type": "collection_centre",
            "locality": "Majestic",
            "receipt_ref": "RCPT-101",
        },
    )
    assert dep.status_code == 201
    cid = dep.json()["id"]

    # Custody officer confirms & transfers between centres
    conf = officer_client.post(
        f"/api/v1/custody/deposits/{cid}/confirm",
        headers=officer_headers,
        json={"status": "acknowledged", "note": "Received and sealed"},
    )
    assert conf.status_code == 200
    assert conf.json()["officially_confirmed"] is True

    tr = officer_client.post(
        f"/api/v1/custody/deposits/{cid}/transfer",
        headers=officer_headers,
        json={"to_centre_id": "central-vault-01", "transfer_note": "Moved to central vault"},
    )
    assert tr.status_code == 201
    ack = officer_client.post(
        f"/api/v1/custody/transfers/{tr.json()['id']}/acknowledge",
        headers=officer_headers,
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"
