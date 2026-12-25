-- FindIt Step 4 Migration: MatchMind Model Versioning & Feedback Store
-- Migration: 008_matchmind_models.sql
-- Reversible via 008_matchmind_models_down.sql.

ALTER TABLE matches ADD COLUMN IF NOT EXISTS model_version TEXT NOT NULL DEFAULT 'matchmind-v1';

CREATE TABLE IF NOT EXISTS matchmind_model_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    version TEXT NOT NULL UNIQUE,
    backend TEXT NOT NULL,
    weights_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    metrics_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    dataset_size INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS matchmind_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id UUID NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'dismissed', 'wrong')),
    features_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_mm_feedback_match ON matchmind_feedback (match_id, created_at);
