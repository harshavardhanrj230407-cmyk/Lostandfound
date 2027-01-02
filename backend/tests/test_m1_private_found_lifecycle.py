from __future__ import annotations

from app.services.campus_service import STATUS_LABELS


def test_found_reports_are_strictly_private_publicly(app_ctx) -> None:
    _, client, _ = app_ctx

    res1 = client.get("/api/v1/reports/found/public")
    assert res1.status_code == 403
    assert "private" in res1.json()["detail"].lower()

    res2 = client.get("/api/v1/search/nearby?report_type=found")
    assert res2.status_code == 403
    assert "privacy" in res2.json()["detail"].lower()

    # Lost reports are also private and disabled on public catalogue endpoints
    res3 = client.get("/api/v1/reports/lost/public")
    assert res3.status_code == 403
    res4 = client.get("/api/v1/search/nearby?report_type=lost")
    assert res4.status_code == 403


def test_canonical_report_lifecycle_status_labels() -> None:
    required = {
        "submitted",
        "verification_pending",
        "matching",
        "possible_match",
        "ownership_verification",
        "handover_scheduled",
        "recovered",
        "closed",
        "no_match",
        "disputed",
        "under_review",
        "info_required",
    }
    assert required.issubset(set(STATUS_LABELS.keys()))
