"""Regression tests for Security Items 1-5 from FindIt audit checklist."""

from __future__ import annotations

import uuid

import pyotp
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.security import utcnow


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "Sec Test User",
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


def test_custody_venue_isolation_and_handover_guard(app_ctx) -> None:
    _, client, container = app_ctx
    v1_id, v1_csrf, v1_tok = _signup_verify_login(client, "v1_sec@example.test")
    v2_id, v2_csrf, v2_tok = _signup_verify_login(client, "v2_sec@example.test")
    finder_id, finder_csrf, finder_tok = _signup_verify_login(client, "finder_sec@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "adm_sec@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    # Register & verify Venue 1
    reg = client.post(
        "/api/v1/venues/register",
        json={
            "legal_name": "Jayanagar Mall Desk",
            "venue_type": "mall",
            "address": "4th Block, Jayanagar",
            "locality_id": "blr-jayanagar",
            "latitude": 12.925,
            "longitude": 77.5938,
            "official_email": "desk@jayanagarmall.example.test",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {v1_tok}", "X-CSRF-Token": v1_csrf},
    )
    assert reg.status_code == 201, reg.text
    venue1_id = reg.json()["id"]
    ver = client.post(
        f"/api/v1/admin/venues/{venue1_id}/review",
        json={
            "decision": "verified",
            "reason": "Verified mall desk.",
            "email_domain_verified": True,
            "document_reviewed": True,
            "callback_confirmed": True,
        },
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert ver.status_code == 200, ver.text

    # Re-login v1 (now role='venue') and set v2 as another unrelated venue account
    v1_login = client.post(
        "/api/v1/auth/login", json={"email": "v1_sec@example.test", "password": "StrongPass!2026"}
    )
    v1_tok = v1_login.json()["access_token"]
    v1_csrf = v1_login.json()["csrf_token"]
    container.db.execute("UPDATE users SET role = 'venue' WHERE id = ?", (v2_id,))
    v2_login = client.post(
        "/api/v1/auth/login", json={"email": "v2_sec@example.test", "password": "StrongPass!2026"}
    )
    v2_tok = v2_login.json()["access_token"]
    v2_csrf = v2_login.json()["csrf_token"]

    found = client.post(
        "/api/v1/reports/found",
        json={
            "category": "wallet",
            "description": "Black wallet found near mall entrance.",
            "color": "black",
            "found_at": utcnow().isoformat(),
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "held_at_type": "security_desk",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    ).json()

    decl = client.post(
        "/api/v1/custody/deposits",
        json={
            "found_report_id": found["id"],
            "venue_id": venue1_id,
            "centre_name": "Jayanagar Mall Desk",
            "centre_type": "verified_venue",
            "locality": "Jayanagar",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    )
    assert decl.status_code == 201, decl.text
    cid = decl.json()["id"]

    # Unrelated venue v2 CANNOT view or confirm Venue 1's custody record
    assert (
        client.get(
            f"/api/v1/custody/deposits/{cid}",
            headers={"Authorization": f"Bearer {v2_tok}"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/custody/deposits/{cid}/confirm",
            json={"status": "acknowledged", "note": "Unrelated venue hijack attempt"},
            headers={"Authorization": f"Bearer {v2_tok}", "X-CSRF-Token": v2_csrf},
        ).status_code
        == 403
    )

    # Venue 1 CANNOT mark handed_over without a verified claim
    assert (
        client.post(
            f"/api/v1/custody/deposits/{cid}/confirm",
            json={"status": "handed_over", "note": "No claim exists yet"},
            headers={"Authorization": f"Bearer {v1_tok}", "X-CSRF-Token": v1_csrf},
        ).status_code
        == 400
    )

    # Venue 1 CAN acknowledge receipt
    ok = client.post(
        f"/api/v1/custody/deposits/{cid}/confirm",
        json={"status": "acknowledged", "note": "Received at Venue 1 desk"},
        headers={"Authorization": f"Bearer {v1_tok}", "X-CSRF-Token": v1_csrf},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["officially_confirmed"] is True
    assert finder_id and v1_id


def test_claim_cannot_pass_on_guessed_brand_and_color_alone(app_ctx) -> None:
    _, client, container = app_ctx
    now_iso = utcnow().isoformat()
    owner_id, owner_csrf, owner_tok = _signup_verify_login(client, "guess_owner@example.test")
    finder_id, finder_csrf, finder_tok = _signup_verify_login(client, "guess_finder@example.test")

    # Lost report with NO private proof (empty PrivateProofDetails) + found report with NO inspection_notes
    lost = client.post(
        "/api/v1/reports/lost",
        json={
            "category": "wallet",
            "title": "Black Wildcraft wallet",
            "description": "Black Wildcraft wallet lost near Jayanagar.",
            "brand": "Wildcraft",
            "color": "Black",
            "lost_at": now_iso,
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "private_proof": {},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    ).json()
    found = client.post(
        "/api/v1/reports/found",
        json={
            "category": "wallet",
            "description": "Black Wildcraft wallet found near Jayanagar.",
            "brand": "Wildcraft",
            "color": "Black",
            "found_at": now_iso,
            "latitude": 12.9251,
            "longitude": 77.5939,
            "approx_area_name": "Jayanagar",
            "held_at_type": "finder",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    ).json()

    match = container.db.fetchone(
        "SELECT id FROM matches WHERE lost_report_id = ? AND found_report_id = ?",
        (lost["id"], found["id"]),
    )
    assert match is not None

    started = client.post(
        "/api/v1/claims/start",
        json={"match_id": match["id"], "captcha_token": "dev-captcha-token"},
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    assert started.status_code == 201, started.text
    claim_id = started.json()["claim_id"]
    answers = [
        {"question_id": q["question_id"], "answer": "Wildcraft Black Jayanagar"}
        for q in started.json()["questions"]
    ]
    sub = client.post(
        f"/api/v1/claims/{claim_id}/verify",
        json={"answers": answers},
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    assert sub.status_code == 200, sub.text
    assert sub.json()["passed"] is False
    assert owner_id and finder_id


def test_db_transaction_rollback_and_persistent_trustguard_key(app_ctx) -> None:
    app, client, container = app_ctx

    # Verify DB transaction rolls back on exception
    uid = str(uuid.uuid4())
    now_iso = utcnow().isoformat()
    with pytest.raises(RuntimeError, match="boom"):
        with container.db.transaction(rls_user_id=uid, rls_role="admin") as tx:
            tx.execute(
                """
                INSERT INTO users (
                    id, email, email_verified, password_hash, full_name, role,
                    status, created_at, updated_at
                ) VALUES (?, ?, TRUE, 'hash', 'Rollback User', 'user', 'active', ?, ?)
                """,
                (uid, "rollback@example.test", now_iso, now_iso),
            )
            raise RuntimeError("boom")
    assert container.db.fetchone("SELECT id FROM users WHERE id = ?", (uid,)) is None

    # Verify configured Ed25519 TrustGuard key is loaded instead of ephemeral
    priv = Ed25519PrivateKey.generate()
    pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    app.state.container.settings = type(app.state.container.settings)(
        **{**app.state.container.settings.__dict__, "trustguard_signing_key_pem": pem}
    )
    app.state.trustguard_signing_key = None

    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "tg_cfg_adm@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    cp = client.post(
        "/api/v1/admin/trustguard/checkpoints",
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert cp.status_code == 201, cp.text
    assert cp.json()["key_mode"] == "configured"
    assert "external_anchor_bundle" in cp.json()
