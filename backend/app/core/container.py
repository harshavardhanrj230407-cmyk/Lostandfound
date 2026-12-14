"""Application dependency container wiring security, storage, DB, and services."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.captcha import CaptchaVerifier
from app.core.config import Settings, get_settings
from app.core.crypto import CryptoService, LocalEnvelopeKMS
from app.core.email import EmailSender
from app.core.moderation import MalwareScanner
from app.core.security import (
    CSRFService,
    JWTService,
    PasswordService,
    SlidingWindowRateLimiter,
    TOTPService,
)
from app.core.storage import PrivateMediaStorage
from app.db.database import Database
from app.services.audit import AuditService
from app.services.embeddings import EmbeddingService


@dataclass
class AppContainer:
    settings: Settings
    db: Database
    crypto: CryptoService
    passwords: PasswordService
    jwt: JWTService
    totp: TOTPService
    csrf: CSRFService
    rate_limiter: SlidingWindowRateLimiter
    captcha: CaptchaVerifier
    email: EmailSender
    malware_scanner: MalwareScanner
    storage: PrivateMediaStorage
    audit: AuditService
    embeddings: EmbeddingService


def build_container(settings: Settings | None = None) -> AppContainer:
    cfg = settings or get_settings()
    db = Database(cfg.database_url)
    kms = LocalEnvelopeKMS({1: cfg.kms_master_key}, current_version=1)
    crypto = CryptoService(
        kms=kms,
        pii_hmac_key=cfg.pii_hmac_key,
        column_master_key=cfg.kms_master_key,
    )
    return AppContainer(
        settings=cfg,
        db=db,
        crypto=crypto,
        passwords=PasswordService(
            time_cost=1 if cfg.env == "test" else 3,
            memory_cost=8192 if cfg.env == "test" else 65536,
            parallelism=1 if cfg.env == "test" else 4,
        ),
        jwt=JWTService(secret=cfg.jwt_secret, ttl_minutes=cfg.access_token_ttl_minutes),
        totp=TOTPService(),
        csrf=CSRFService(secret=cfg.csrf_secret),
        rate_limiter=SlidingWindowRateLimiter(redis_url=cfg.redis_url),
        captcha=CaptchaVerifier(provider=cfg.captcha_provider, secret=cfg.captcha_secret),
        email=EmailSender(
            provider=cfg.email_provider,
            sender=cfg.email_from,
            smtp_host=cfg.smtp_host,
            smtp_port=cfg.smtp_port,
            smtp_username=cfg.smtp_username,
            smtp_password=cfg.smtp_password,
            smtp_starttls=cfg.smtp_starttls,
        ),
        malware_scanner=MalwareScanner(
            host=cfg.clamav_host,
            port=cfg.clamav_port,
            required=cfg.clamav_required,
        ),
        storage=PrivateMediaStorage(
            backend=cfg.storage_backend,
            local_dir=cfg.local_storage_dir,
            signing_secret=cfg.media_signing_secret,
            signed_url_ttl_seconds=cfg.signed_url_ttl_seconds,
            s3_bucket=cfg.s3_bucket,
            s3_endpoint_url=cfg.s3_endpoint_url,
            s3_region=cfg.s3_region,
            s3_access_key_id=cfg.s3_access_key_id,
            s3_secret_access_key=cfg.s3_secret_access_key,
        ),
        audit=AuditService(db=db),
        embeddings=EmbeddingService(backend=cfg.embedding_backend),
    )
