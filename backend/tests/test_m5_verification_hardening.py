"""Step 5 tests: advisory claim risk scoring, duplicate claimants, and dispute resolution."""

from __future__ import annotations

import uuid

import pyotp

from app.core.security import utcnow
from app.core.trust_safety import evaluate_claim_risk


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "Trust Test User",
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


def test_evaluate_claim_risk_advisory_only() -> None:
    clean = evaluate_claim_risk(claimant_email="citizen@example.test")
    assert clean["risk_score"] == 0
    assert clean["risk_level"] == "low"
    assert clean["requires_human_review"] is False
    assert clean["auto_decision_applied"] is False

    elevated = evaluate_claim_risk(
        claimant_email="throwaway@mailinator.com",
        attempt_count=2,
        duplicate_claimants_on_item=3,
        failed_claims_history=2,
        recent_claims_history=6,
    )
    assert elevated["risk_score"] == 100
    assert elevated["risk_level"] == "high"
    assert elevated["requires_human_review"] is True
    assert elevated["auto_decision_applied"] is False
    codes = {r["code"] for r in elevated["reasons"]}
    assert "duplicate_claimants_on_item" in codes
    assert "disposable_email_domain" in codes
    assert "prior_failed_claims" in codes


def test_claim_risk_and_dispute_resolution_workflow(app_ctx) -> None:
    _, client, container = app_ctx
    now_iso = utcnow().isoformat()

    owner_id, owner_csrf, owner_tok = _signup_verify_login(client, "owner_m5@example.test")
    other_id, _, _ = _signup_verify_login(client, "other_m5@example.test")
    finder_id, finder_csrf, finder_tok = _signup_verify_login(client, "finder_m5@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "admin_m5@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    lost = client.post(
        "/api/v1/reports/lost",
        json={
            "category": "phone",
            "title": "Blue smartphone lost",
            "description": "Blue smartphone lost near Indiranagar metro.",
            "brand": "Samsung",
            "color": "Blue",
            "lost_at": now_iso,
            "latitude": 12.9784,
            "longitude": 77.6408,
            "approx_area_name": "Indiranagar",
            "private_proof": {"serial_last4": "5544", "custom_facts": ["Blue case"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    ).json()
    found = client.post(
        "/api/v1/reports/found",
        json={
            "category": "phone",
            "description": "Blue smartphone found near Indiranagar metro.",
            "brand": "Samsung",
            "color": "Blue",
            "found_at": now_iso,
            "latitude": 12.9786,
            "longitude": 77.6410,
            "approx_area_name": "Indiranagar",
            "held_at_type": "security_desk",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    ).json()

    existing_match = container.db.fetchone(
        "SELECT id FROM matches WHERE lost_report_id = ? AND found_report_id = ?",
        (lost["id"], found["id"]),
    )
    if existing_match:
        match_id = existing_match["id"]
    else:
        match_id = str(uuid.uuid4())
        container.db.execute(
            """
            INSERT INTO matches (
                id, lost_report_id, found_report_id, score_total, score_text, score_image,
                score_location, score_time, score_attributes, distance_km, explanation,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, 0.9, 0.9, 0.0, 0.9, 0.9, 0.9, 0.1, '[]', 'notified', ?, ?)
            """,
            (match_id, lost["id"], found["id"], now_iso, now_iso),
        )
    claim1_id = str(uuid.uuid4())
    claim2_id = str(uuid.uuid4())
    for cid, claimant in [(claim1_id, owner_id), (claim2_id, other_id)]:
        container.db.execute(
            """
            INSERT INTO claims (
                id, match_id, lost_report_id, found_report_id, claimant_id, finder_id,
                status, questions_ciphertext, questions_iv, questions_tag, questions_wrapped_dek,
                attempt_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending_verification', ?, ?, ?, ?, 2, ?, ?)
            """,
            (
                cid,
                match_id,
                lost["id"],
                found["id"],
                claimant,
                finder_id,
                b"\x00",
                b"\x00",
                b"\x00",
                b"\x00",
                now_iso,
                now_iso,
            ),
        )

    # Regular user denied admin trust endpoints
    assert (
        client.get(
            f"/api/v1/admin/claims/{claim1_id}/risk",
            headers={"Authorization": f"Bearer {owner_tok}"},
        ).status_code
        == 403
    )

    # Admin sees duplicate claimant risk signal (advisory only)
    risk = client.get(
        f"/api/v1/admin/claims/{claim1_id}/risk",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert risk.status_code == 200, risk.text
    assert risk.json()["duplicate_claimants_on_item"] == 2
    assert risk.json()["auto_decision_applied"] is False
    assert risk.json()["risk_score"] >= 40

    # Open dispute appeal as claimant
    dispute = client.post(
        f"/api/v1/claims/{claim1_id}/dispute",
        json={"reason": "I can provide the original purchase receipt for review."},
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    assert dispute.status_code == 200, dispute.text
    assert dispute.json()["status"] == "disputed"

    # Admin lists disputed claims and resolves human decision
    listed = client.get(
        "/api/v1/admin/claims/disputed",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert listed.status_code == 200, listed.text
    assert any(c["id"] == claim1_id for c in listed.json()["disputed_claims"])

    resolved = client.post(
        f"/api/v1/admin/claims/{claim1_id}/resolve-dispute",
        json={
            "decision": "approve_for_handover",
            "reason": "Verified receipt matches serial number during manual review.",
        },
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "verified"

    audit_row = container.db.fetchone(
        "SELECT action FROM audit_logs WHERE action = 'claim.dispute_resolved' AND resource_id = ?",
        (claim1_id,),
    )
    assert audit_row is not None
