"""Step 7 tests: TrustGuard Ed25519 audit checkpoints, tamper detection, and RBAC."""

from __future__ import annotations

import pyotp

from app.services.trustguard import (
    create_audit_checkpoint,
    generate_ed25519_keypair,
    verify_audit_checkpoint,
)


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "TrustGuard User",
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


def test_ed25519_checkpoint_sign_verify_and_tamper_detection(app_ctx) -> None:
    _, _, container = app_ctx
    priv, _ = generate_ed25519_keypair()
    cp = create_audit_checkpoint(container.db, priv)
    assert cp["checkpoint_seq"] == 1
    assert verify_audit_checkpoint(cp) is True

    # Tampering with entry_count or last_entry_hash invalidates signature
    tampered = {**cp, "entry_count": cp["entry_count"] + 1}
    assert verify_audit_checkpoint(tampered) is False

    tampered_hash = {**cp, "last_entry_hash": "deadbeef" * 8}
    assert verify_audit_checkpoint(tampered_hash) is False


def test_trustguard_checkpoint_api_rbac(app_ctx) -> None:
    _, client, container = app_ctx
    _, user_csrf, user_tok = _signup_verify_login(client, "user_tg@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "admin_tg@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    # Regular user denied
    assert (
        client.post(
            "/api/v1/admin/trustguard/checkpoints",
            headers={"Authorization": f"Bearer {user_tok}", "X-CSRF-Token": user_csrf},
        ).status_code
        == 403
    )

    # MFA-verified admin can sign and list checkpoints
    created = client.post(
        "/api/v1/admin/trustguard/checkpoints",
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert created.status_code == 201, created.text
    assert created.json()["signature_valid"] is True

    listed = client.get(
        "/api/v1/admin/trustguard/checkpoints",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["checkpoints"]) >= 1
    assert listed.json()["checkpoints"][0]["signature_valid"] is True
