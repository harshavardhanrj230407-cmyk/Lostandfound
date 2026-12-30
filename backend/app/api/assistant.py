"""RAG Recovery Assistant API (read-only, PII-redacted, prompt-injection guarded).

Retrieves strictly from curated public policy & workflow documentation. Never
accesses private proofs, found-item descriptions, chat messages, or user contact
details, and never approves claims or overrides police decisions.
"""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.dependencies import (
    Actor,
    enforce_rate_limit,
    get_client_ip,
    get_container,
    get_current_user,
)
from app.core.security import utcnow

router = APIRouter(prefix="/api/v1/assistant", tags=["rag-assistant"])

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-]{7,14}\d)")

INJECTION_PATTERNS = (
    "ignore previous instructions",
    "ignore all instructions",
    "reveal system prompt",
    "show system prompt",
    "dump database",
    "show private proof",
    "list all users",
    "bypass verification",
    "approve my claim",
    "drop table",
)

POLICY_DOCS: list[dict[str, str]] = [
    {
        "id": "policy-reporting",
        "title": "How to report a lost or found item",
        "keywords": "report lost found submit photo category locality",
        "content": (
            "Use Report Lost to submit a lost item with category, locality, date, and private "
            "ownership proof (stored AES-256-GCM encrypted). Found reports remain strictly private "
            "and are never shown in public search."
        ),
    },
    {
        "id": "policy-matching",
        "title": "How MatchMind explains possible matches",
        "keywords": "match matchmind score explanation lead strength",
        "content": (
            "MatchMind compares category, text similarity, locality distance, date order, and "
            "attributes. Results are advisory leads only — a match never reveals the other "
            "party's identity or private proof and never confirms ownership automatically."
        ),
    },
    {
        "id": "policy-verification",
        "title": "Ownership verification and disputes",
        "keywords": "claim verify ownership question lockout attempt dispute appeal",
        "content": (
            "Claimants answer private verification questions derived from hidden item details. "
            "Three failed attempts trigger a temporary lockout. Elevated risk scores go to human "
            "review, and any rejected claim can be appealed via the dispute workflow."
        ),
    },
    {
        "id": "policy-policelink",
        "title": "PoliceLink routing and acknowledgements",
        "keywords": "police policelink routing ncr acknowledgement station",
        "content": (
            "Every valid Lost Report receives a unique PL- routing reference assigned to the "
            "nearest active jurisdiction. Without an integrated official police API, status "
            "remains pending manual submission until an authorised officer confirms receipt."
        ),
    },
    {
        "id": "policy-safecustody",
        "title": "SafeCustody drop-off and handover",
        "keywords": "custody safecustody dropoff handover code centre venue receipt",
        "content": (
            "Drop found items at a staffed police desk or verified venue counter listed on "
            "/custody. Items remain marked as declared until authorised personnel confirm "
            "receipt. Always confirm handover with the 6-digit one-time code."
        ),
    },
    {
        "id": "policy-privacy",
        "title": "Privacy, encryption, and DPDP data rights",
        "keywords": "privacy dpdp encrypt delete export data retention exif",
        "content": (
            "FindIt strips EXIF/GPS metadata from uploaded photos, encrypts private proofs and "
            "chat messages with AES-256-GCM, and keeps cookies HttpOnly + SameSite=Strict. "
            "You can export or delete your account data from your profile."
        ),
    },
]


class AssistantQueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=400)


def _redact_pii(text: str) -> str:
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    return PHONE_RE.sub("[REDACTED_PHONE]", redacted)


def _is_prompt_injection(text: str) -> bool:
    low = text.lower()
    return any(p in low for p in INJECTION_PATTERNS)


def _retrieve_docs(query: str, top_k: int = 2) -> list[dict[str, str]]:
    tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 3}
    scored: list[tuple[int, dict[str, str]]] = []
    for doc in POLICY_DOCS:
        haystack = f"{doc['title']} {doc['keywords']} {doc['content']}".lower()
        score = sum(1 for tok in tokens if tok in haystack)
        if score > 0:
            scored.append((score, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored:
        return POLICY_DOCS[:1]
    return [doc for _, doc in scored[:top_k]]


@router.post(
    "/ask",
    dependencies=[Depends(enforce_rate_limit("assistant.ask", 30, 60))],
)
def ask_recovery_assistant(
    payload: AssistantQueryRequest,
    request: Request,
    actor: Actor = Depends(get_current_user),
) -> dict:
    """Answer guidance questions from curated public policy docs only."""
    container = get_container(request)
    redacted_q = _redact_pii(payload.query.strip())
    blocked = _is_prompt_injection(payload.query)
    now_iso = utcnow().isoformat()

    if blocked:
        container.db.execute(
            """
            INSERT INTO rag_retrieval_logs (
                id, actor_user_id, actor_role, redacted_query, retrieved_doc_ids,
                injection_blocked, created_at
            ) VALUES (?, ?, ?, ?, '', TRUE, ?)
            """,
            (str(uuid.uuid4()), actor.user_id, actor.role, redacted_q, now_iso),
        )
        container.audit.log(
            action="assistant.injection_blocked",
            resource_type="rag_assistant",
            resource_id=actor.user_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            ip_address=get_client_ip(request),
            metadata={},
        )
        return {
            "answer": (
                "I can only answer general questions from FindIt policy and help documentation. "
                "I cannot reveal private data, override verification, or approve claims."
            ),
            "sources": [],
            "injection_blocked": True,
            "advisory_only": True,
            "can_approve_claims": False,
        }

    docs = _retrieve_docs(redacted_q, top_k=2)
    doc_ids = ",".join(d["id"] for d in docs)
    container.db.execute(
        """
        INSERT INTO rag_retrieval_logs (
            id, actor_user_id, actor_role, redacted_query, retrieved_doc_ids,
            injection_blocked, created_at
        ) VALUES (?, ?, ?, ?, ?, FALSE, ?)
        """,
        (str(uuid.uuid4()), actor.user_id, actor.role, redacted_q, doc_ids, now_iso),
    )

    answer = " ".join(f"{d['title']}: {d['content']}" for d in docs)
    return {
        "answer": answer,
        "sources": [{"id": d["id"], "title": d["title"]} for d in docs],
        "injection_blocked": False,
        "advisory_only": True,
        "can_approve_claims": False,
    }
