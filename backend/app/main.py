"""FindIt FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin_profile import router as admin_profile_router
from app.api.auth import router as auth_router
from app.api.claims_chat_handover import router as claims_chat_handover_router
from app.api.matches import router as matches_router
from app.api.reports import router as reports_router
from app.core.config import Settings, get_settings
from app.core.container import build_container
from app.core.middleware import SecurityHeadersMiddleware
from app.services.matching import MatchingEngine


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(
        title="FindIt Secure Lost & Found API",
        version="1.0.0",
        description=(
            "Privacy-preserving Lost & Found platform with AES-256-GCM envelope encryption, "
            "Argon2id auth, TOTP MFA, semantic + geo matching, multi-attempt verification, "
            "encrypted chat, and 6-digit handover codes."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
    )

    container = build_container(cfg)
    app.state.container = container
    matcher = MatchingEngine(container)
    app.state.on_report_changed = matcher.run_for_report

    app.add_middleware(SecurityHeadersMiddleware, is_production=cfg.is_production)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    app.include_router(auth_router)
    app.include_router(reports_router)
    app.include_router(matches_router)
    app.include_router(claims_chat_handover_router)
    app.include_router(admin_profile_router)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "env": cfg.env}

    return app


app = create_app()
