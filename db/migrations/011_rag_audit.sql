-- FindIt Step 8 Migration: RAG Recovery Assistant Retrieval Audit Log
-- Migration: 011_rag_audit.sql
-- Reversible via 011_rag_audit_down.sql.

CREATE TABLE IF NOT EXISTS rag_retrieval_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_role TEXT NOT NULL,
    redacted_query TEXT NOT NULL,
    retrieved_doc_ids TEXT NOT NULL DEFAULT '',
    injection_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_rag_logs_created ON rag_retrieval_logs (created_at);
