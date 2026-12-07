-- Einmalig als Datenbank-Admin im Supabase-Projekt Gen-AI ausführen.
-- Bestehende Rolle und ihr Passwort bleiben bei erneutem Ausführen erhalten.
BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'radar_app') THEN
        CREATE ROLE radar_app LOGIN;
    END IF;
END;
$$;

GRANT USAGE ON SCHEMA radar TO radar_app;
GRANT SELECT, INSERT ON radar.use_cases, radar.assessment_runs TO radar_app;
GRANT INSERT ON radar.assessment_sources TO radar_app;
GRANT SELECT ON radar.source_documents, radar.source_passages TO radar_app;

COMMIT;
