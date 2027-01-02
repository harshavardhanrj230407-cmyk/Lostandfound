-- FindIt MatchMind + RAG Evidence Verification Engine
-- Migration: 016_matchmind_rag_evidence.sql
-- Reversible via 016_matchmind_rag_evidence_down.sql.

-- 1. Extend matches with decision state, validation, and full version traceability
ALTER TABLE matches
    ADD COLUMN IF NOT EXISTS decision_state TEXT NOT NULL DEFAULT 'possible_candidate'
        CHECK (decision_state IN (
            'strong_candidate', 'possible_candidate', 'insufficient_evidence',
            'low_compatibility', 'rejected_candidate', 'human_review_required'
        )),
    ADD COLUMN IF NOT EXISTS embedding_model_id TEXT NOT NULL DEFAULT 'deterministic-384d',
    ADD COLUMN IF NOT EXISTS llm_provider TEXT NOT NULL DEFAULT 'none',
    ADD COLUMN IF NOT EXISTS prompt_version TEXT NOT NULL DEFAULT 'rag-compare-v1',
    ADD COLUMN IF NOT EXISTS retrieval_config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS scoring_config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS validation_passed BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS validation_errors_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS is_provisional_score BOOLEAN NOT NULL DEFAULT TRUE;

CREATE INDEX IF NOT EXISTS idx_matches_decision_state ON matches (decision_state, created_at);

-- 2. Traceable RAG Evidence, Attribute Comparison, Contradiction & Validation records
CREATE TABLE IF NOT EXISTS match_evidence_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id UUID REFERENCES matches(id) ON DELETE CASCADE,
    lost_report_id UUID NOT NULL REFERENCES lost_reports(id) ON DELETE CASCADE,
    found_report_id UUID NOT NULL REFERENCES found_reports(id) ON DELETE CASCADE,
    evidence_context_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    attribute_comparisons_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    contradictions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    multimodal_analysis_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    validation_result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    engine_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_match_evidence_pair ON match_evidence_records (lost_report_id, found_report_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_match_evidence_match ON match_evidence_records (match_id);

-- 3. Human review records for contradictions, validation failures, and uncertain matches
CREATE TABLE IF NOT EXISTS match_human_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id UUID NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    reviewer_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reviewer_role TEXT NOT NULL,
    trigger_reason TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('confirmed', 'dismissed', 'wrong', 'needs_info')),
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_match_human_reviews_match ON match_human_reviews (match_id, created_at DESC);
