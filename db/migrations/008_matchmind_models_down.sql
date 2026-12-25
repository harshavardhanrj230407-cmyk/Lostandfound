-- Rollback for FindIt Step 4 Migration (008_matchmind_models.sql)

DROP TABLE IF EXISTS matchmind_feedback;
DROP TABLE IF EXISTS matchmind_model_versions;
ALTER TABLE matches DROP COLUMN IF EXISTS model_version;
