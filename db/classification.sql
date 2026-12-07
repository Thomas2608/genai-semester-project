-- Feste Risikoklassen für Prüfläufe (radar.assessment_runs.report->>'risk_level').
--
-- Im Supabase SQL Editor ausführen. Wiederholbar.
-- Erlaubt sind nur noch: verboten | hoch | begrenzt | minimal
-- (dieselben Werte wie RISK_LEVELS in mcp-server/classification.py).
--
-- NOT VALID: Alte Prüfläufe (z. B. mit "hochrisiko" oder "unklar" aus dem
-- ersten RAG-Workflow) bleiben stehen; geprüft werden nur neue und geänderte
-- Zeilen. Wer die Altdaten bereinigen will, siehe Abschnitt unten.

alter table radar.assessment_runs
    drop constraint if exists assessment_runs_risk_level_check;

alter table radar.assessment_runs
    add constraint assessment_runs_risk_level_check
    check (
        report ? 'risk_level'
        and report->>'risk_level' in ('verboten', 'hoch', 'begrenzt', 'minimal')
    ) not valid;

comment on constraint assessment_runs_risk_level_check on radar.assessment_runs is
    'Risikoklasse nach KI-VO: verboten | hoch | begrenzt | minimal';

-- Kontrolle: Wie viele alte Prüfläufe haben eine andere Risikoklasse?
select report->>'risk_level' as risk_level, count(*)
from radar.assessment_runs
group by 1
order by 1;

-- Optional: Altdaten umschlüsseln und danach den Check für alle Zeilen
-- aktivieren. Nur nach Absprache im Team ausführen.
--
-- update radar.assessment_runs
--    set report = jsonb_set(report, '{risk_level}', to_jsonb(case report->>'risk_level'
--        when 'hochrisiko' then 'hoch'
--        when 'transparenzpflicht' then 'begrenzt'
--        when 'limited' then 'begrenzt'
--        when 'high' then 'hoch'
--        else report->>'risk_level' end))
--  where report->>'risk_level' not in ('verboten', 'hoch', 'begrenzt', 'minimal');
-- alter table radar.assessment_runs validate constraint assessment_runs_risk_level_check;
