"""TrustGuard Ed25519 signed audit checkpoints & hash-chain verification."""

from __future__ import annotations

import uuid
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from app.core.security import utcnow
from app.db.database import Database


def generate_ed25519_keypair() -> tuple[Ed25519PrivateKey, str]:
    """Generate a fresh Ed25519 signing key and PEM-encoded public key."""
    priv = Ed25519PrivateKey.generate()
    pub_pem = (
        priv.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )
    return priv, pub_pem


def canonical_checkpoint_payload(
    checkpoint_seq: int, last_entry_hash: str, entry_count: int
) -> bytes:
    return f"findit-audit-checkpoint:v1:{checkpoint_seq}:{entry_count}:{last_entry_hash}".encode()


def create_audit_checkpoint(db: Database, private_key: Ed25519PrivateKey) -> dict[str, Any]:
    """Sign the current head of `audit_logs` with Ed25519 and persist a checkpoint."""
    head = db.fetchone("SELECT entry_hash FROM audit_logs ORDER BY created_at DESC LIMIT 1")
    count_row = db.fetchone("SELECT COUNT(*) AS cnt FROM audit_logs")
    seq_row = db.fetchone(
        "SELECT COALESCE(MAX(checkpoint_seq), 0) AS max_seq FROM audit_checkpoints"
    )

    last_hash = str(head["entry_hash"]) if head else "GENESIS"
    entry_count = int(count_row["cnt"]) if count_row else 0
    next_seq = (int(seq_row["max_seq"]) if seq_row else 0) + 1

    payload = canonical_checkpoint_payload(next_seq, last_hash, entry_count)
    sig_hex = private_key.sign(payload).hex()
    pub_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )

    cid = str(uuid.uuid4())
    now_iso = utcnow().isoformat()
    db.execute(
        """
        INSERT INTO audit_checkpoints (
            id, checkpoint_seq, last_entry_hash, entry_count, signature_hex, public_key_pem, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (cid, next_seq, last_hash, entry_count, sig_hex, pub_pem, now_iso),
    )
    return {
        "id": cid,
        "checkpoint_seq": next_seq,
        "last_entry_hash": last_hash,
        "entry_count": entry_count,
        "signature_hex": sig_hex,
        "public_key_pem": pub_pem,
        "created_at": now_iso,
        "signature_valid": True,
    }


def verify_audit_checkpoint(row: dict[str, Any]) -> bool:
    """Verify the Ed25519 signature of a persisted audit checkpoint."""
    try:
        pub = serialization.load_pem_public_key(str(row["public_key_pem"]).encode("ascii"))
        if not isinstance(pub, Ed25519PublicKey):
            return False
        payload = canonical_checkpoint_payload(
            int(row["checkpoint_seq"]),
            str(row["last_entry_hash"]),
            int(row["entry_count"]),
        )
        pub.verify(bytes.fromhex(str(row["signature_hex"])), payload)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def list_audit_checkpoints(db: Database) -> list[dict[str, Any]]:
    rows = db.fetchall("SELECT * FROM audit_checkpoints ORDER BY checkpoint_seq DESC LIMIT 50")
    return [
        {
            "id": r["id"],
            "checkpoint_seq": int(r["checkpoint_seq"]),
            "last_entry_hash": r["last_entry_hash"],
            "entry_count": int(r["entry_count"]),
            "signature_hex": r["signature_hex"],
            "public_key_pem": r["public_key_pem"],
            "created_at": r["created_at"],
            "signature_valid": verify_audit_checkpoint(r),
        }
        for r in rows
    ]
