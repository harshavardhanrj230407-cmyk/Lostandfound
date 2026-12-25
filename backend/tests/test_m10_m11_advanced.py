"""Step 10 & 11 tests: privacy-preserving hotspots, QR stations, and Evidence Integrity Passport."""

from __future__ import annotations

import pyotp

from app.core.security import utcnow


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "Advanced User",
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


def test_hotspots_k_anonymity_and_passport_and_stations(app_ctx) -> None:
    _, client, container = app_ctx
    _uid, csrf, tok = _signup_verify_login(client, "adv_owner@example.test")
    _sid, _sc, stranger_tok = _signup_verify_login(client, "adv_stranger@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "adv_admin@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    now_iso = utcnow().isoformat()
    # Two lost reports in the same ~1.1km grid cell (12.93, 77.59) -> appears in hotspots
    r1 = client.post(
        "/api/v1/reports/lost",
        json={
            "category": "wallet",
            "title": "Black wallet 1",
            "description": "Lost near Jayanagar 4th block.",
            "lost_at": now_iso,
            "latitude": 12.9251,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "private_proof": {"serial_last4": "1111", "custom_facts": ["Secret proof 1"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {tok}", "X-CSRF-Token": csrf},
    ).json()
    client.post(
        "/api/v1/reports/lost",
        json={
            "category": "keys",
            "title": "Bike keys 2",
            "description": "Lost near Jayanagar metro.",
            "lost_at": now_iso,
            "latitude": 12.9262,
            "longitude": 77.5941,
            "approx_area_name": "Jayanagar",
            "private_proof": {"serial_last4": "2222", "custom_facts": ["Secret proof 2"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {tok}", "X-CSRF-Token": csrf},
    )
    # One isolated report far away -> suppressed by k >= 2 anonymity
    client.post(
        "/api/v1/reports/lost",
        json={
            "category": "bag",
            "title": "Isolated bag",
            "description": "Lost near Hebbal lake.",
            "lost_at": now_iso,
            "latitude": 13.0358,
            "longitude": 77.5970,
            "approx_area_name": "Hebbal",
            "private_proof": {"serial_last4": "3333", "custom_facts": ["Secret proof 3"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {tok}", "X-CSRF-Token": csrf},
    )

    hs = client.get("/api/v1/intelligence/hotspots?city=Bengaluru&min_count=2")
    assert hs.status_code == 200, hs.text
    hotspots = hs.json()["hotspots"]
    assert len(hotspots) == 1
    assert hotspots[0]["report_count"] == 2
    assert hotspots[0]["lat_cell"] == 12.93

    # QR Recovery Station: regular user blocked, admin allowed, public list works
    assert (
        client.post(
            "/api/v1/stations",
            json={
                "station_code": "QR-JAY-01",
                "label": "Jayanagar Metro Desk",
                "locality": "Jayanagar",
            },
            headers={"Authorization": f"Bearer {tok}", "X-CSRF-Token": csrf},
        ).status_code
        == 403
    )
    st = client.post(
        "/api/v1/stations",
        json={
            "station_code": "QR-JAY-01",
            "label": "Jayanagar Metro Desk",
            "station_type": "qr_desk",
            "locality": "Jayanagar",
        },
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert st.status_code == 201, st.text
    listed = client.get("/api/v1/stations?city=Bengaluru")
    assert listed.status_code == 200
    assert any(s["station_code"] == "QR-JAY-01" for s in listed.json()["stations"])

    # Evidence Integrity Passport: IDOR blocked for stranger, safe digest for owner
    assert (
        client.get(
            f"/api/v1/reports/lost/{r1['id']}/passport",
            headers={"Authorization": f"Bearer {stranger_tok}"},
        ).status_code
        == 403
    )
    passport = client.get(
        f"/api/v1/reports/lost/{r1['id']}/passport",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert passport.status_code == 200, passport.text
    pdata = passport.json()
    assert len(pdata["integrity_sha256"]) == 64
    assert pdata["private_proof_exposed"] is False
    assert "Secret proof 1" not in passport.text
    assert pdata["policelink"] is not None
