-- Rollback for 016_matchmind_rag_evidence.sql

DROP TABLE IF EXISTS match_human_reviews;
DROP TABLE IF EXISTS match_evidence_records;

ALTER TABLE matches
    DROP COLUMN IF EXISTS is_provisional_score,
    DROP COLUMN IF EXISTS validation_errors_json,
    DROP COLUMN IF EXISTS validation_passed,
    DROP COLUMN IF EXISTS scoring_config_json,
    DROP COLUMN IF EXISTS retrieval_config_json,
    DROP COLUMN IF EXISTS prompt_version,
    DROP COLUMN IF EXISTS llm_provider,
    DROP COLUMN IF EXISTS embedding_model_id,
    DROP COLUMN IF EXISTS decision_state;
