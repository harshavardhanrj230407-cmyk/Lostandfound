"""Step 4 tests: MatchMind local ranker, model versioning, non-PII feedback, and RBAC."""

from __future__ import annotations

import json
from pathlib import Path

import pyotp

from app.core.security import utcnow
from app.services.matchmind import (
    DEFAULT_MODEL_PATH,
    MatchMindModel,
    compute_binary_metrics,
    load_active_model,
    train_logistic_ranker,
)


def _signup_verify_login(client, email: str, password: str = "StrongPass!2026"):
    s = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": "MatchMind User",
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


def test_matchmind_logistic_ranker_train_save_load(tmp_path: Path) -> None:
    samples = [
        ([0.92, 0.90, 0.95, 1.00, 0.85], 1),
        ([0.85, 0.80, 0.90, 0.90, 0.78], 1),
        ([0.88, 0.85, 0.88, 0.85, 0.80], 1),
        ([0.30, 0.80, 0.90, 0.00, 0.15], 0),
        ([0.35, 0.75, 0.85, 0.05, 0.20], 0),
        ([0.25, 0.90, 0.90, 0.10, 0.12], 0),
    ]
    model = train_logistic_ranker(samples, version="test-mm-v1", epochs=300, lr=0.8)
    metrics = compute_binary_metrics(model, samples)
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["false_match_rate"] == 0.0

    # Round-trip via safe JSON (no pickle)
    out = tmp_path / "model.json"
    model.save_json(out)
    loaded = MatchMindModel.load_json(out)
    assert loaded.version == "test-mm-v1"
    assert loaded.predict_proba([0.9, 0.9, 0.9, 1.0, 0.8]) > 0.7
    assert loaded.predict_proba([0.2, 0.8, 0.9, 0.0, 0.1]) < 0.3

    # Shipped artifact loads cleanly
    shipped = load_active_model(DEFAULT_MODEL_PATH)
    assert shipped is not None
    assert shipped.version == "matchmind-logistic-v1"


def test_match_version_feedback_and_models_rbac(app_ctx) -> None:
    _, client, container = app_ctx
    now_iso = utcnow().isoformat()

    owner_id, owner_csrf, owner_tok = _signup_verify_login(client, "mm_owner@example.test")
    finder_id, finder_csrf, finder_tok = _signup_verify_login(client, "mm_finder@example.test")
    adm_id, adm_csrf, adm_tok = _signup_verify_login(client, "mm_admin@example.test")
    container.db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (adm_id,))
    adm_mfa = _enable_mfa(client, adm_tok, adm_csrf)

    # Normal user denied /matches/models
    assert (
        client.get(
            "/api/v1/matches/models",
            headers={"Authorization": f"Bearer {owner_tok}"},
        ).status_code
        == 403
    )

    # Admin with MFA can inspect active model
    models_res = client.get(
        "/api/v1/matches/models",
        headers={"Authorization": f"Bearer {adm_mfa}"},
    )
    assert models_res.status_code == 200, models_res.text
    assert models_res.json()["human_review_required"] is True
    assert models_res.json()["active_model"]["version"] == "matchmind-logistic-v1"

    # Create matching lost + found wallet pair and approve both
    lost = client.post(
        "/api/v1/reports/lost",
        json={
            "category": "wallet",
            "title": "Black Wildcraft leather wallet",
            "description": "Black Wildcraft leather wallet lost near Jayanagar metro.",
            "brand": "Wildcraft",
            "color": "Black",
            "distinguishing_marks": "Red stitching",
            "lost_at": now_iso,
            "latitude": 12.925,
            "longitude": 77.5938,
            "approx_area_name": "Jayanagar",
            "private_proof": {"serial_last4": "9988", "custom_facts": ["Secret card"]},
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    ).json()
    found = client.post(
        "/api/v1/reports/found",
        json={
            "category": "wallet",
            "description": "Black Wildcraft leather wallet found near Jayanagar metro.",
            "brand": "Wildcraft",
            "color": "Black",
            "distinguishing_marks": "Red stitching",
            "found_at": now_iso,
            "latitude": 12.9252,
            "longitude": 77.594,
            "approx_area_name": "Jayanagar",
            "held_at_type": "security_desk",
            "captcha_token": "dev-captcha-token",
        },
        headers={"Authorization": f"Bearer {finder_tok}", "X-CSRF-Token": finder_csrf},
    ).json()

    container.db.execute("UPDATE lost_reports SET status = 'open' WHERE id = ?", (lost["id"],))
    container.db.execute("UPDATE found_reports SET status = 'open' WHERE id = ?", (found["id"],))

    rerun = client.post(
        "/api/v1/matches/rerun",
        headers={"Authorization": f"Bearer {adm_mfa}", "X-CSRF-Token": adm_csrf},
    )
    assert rerun.status_code == 200
    assert rerun.json()["matches_processed"] >= 1

    mine = client.get(
        "/api/v1/matches/mine",
        headers={"Authorization": f"Bearer {owner_tok}"},
    ).json()["matches"]
    assert len(mine) >= 1
    match = mine[0]
    assert match["model_version"] == "matchmind-logistic-v1"

    # Human review captures non-PII numeric feedback
    review = client.post(
        f"/api/v1/matches/{match['match_id']}/review",
        json={"outcome": "confirmed", "note": "Looks like my wallet"},
        headers={"Authorization": f"Bearer {owner_tok}", "X-CSRF-Token": owner_csrf},
    )
    assert review.status_code == 200, review.text

    fb = container.db.fetchone(
        "SELECT outcome, features_json FROM matchmind_feedback WHERE match_id = ?",
        (match["match_id"],),
    )
    assert fb is not None
    assert fb["outcome"] == "confirmed"
    raw_feats = fb["features_json"]
    feats = raw_feats if isinstance(raw_feats, dict) else json.loads(raw_feats)
    feats_str = json.dumps(feats)
    assert "score_text" in feats
    assert "mm_owner@example.test" not in feats_str
    assert "Secret card" not in feats_str
    assert owner_id and finder_id
