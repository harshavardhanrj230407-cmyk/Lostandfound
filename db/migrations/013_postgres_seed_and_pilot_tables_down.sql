-- Rollback for 013_postgres_seed_and_pilot_tables.sql

DELETE FROM police_jurisdictions WHERE id IN (
    'blr-jayanagar-ps', 'blr-koramangala-ps', 'blr-indiranagar-ps', 'blr-central-ps'
);
DROP TABLE IF EXISTS anonymous_survey_responses;
DROP TABLE IF EXISTS pilot_feedback;
