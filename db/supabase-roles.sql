-- Im Supabase SQL Editor ausführen, NACHDEM der Dump eingespielt wurde.
-- <PASSWORT_...> durch echte Passwörter ersetzen, diese Datei mit Passwörtern NICHT committen.

-- Rolle für den MCP-Server (gleicher Name wie bisher auf Andis Rechner)
create role radar_app with login password '<PASSWORT_RADAR_APP>';

-- Optional: persönliche Konten wie bisher
-- create role thomas with login password '<PASSWORT_THOMAS>';
-- create role micha  with login password '<PASSWORT_MICHA>';
-- create role oltion with login password '<PASSWORT_OLTION>';

-- Lese- und Schreibrechte im Projektschema
do $$
declare r text;
begin
  foreach r in array array['radar_app'] -- ggf. 'thomas','micha','oltion' ergänzen
  loop
    execute format('grant usage on schema radar to %I', r);
    execute format('grant select, insert, update, delete on all tables in schema radar to %I', r);
    execute format('grant usage, select on all sequences in schema radar to %I', r);
    execute format('alter default privileges in schema radar grant select, insert, update, delete on tables to %I', r);
    execute format('alter default privileges in schema radar grant usage, select on sequences to %I', r);
  end loop;
end $$;

-- Kontrolle: muss die Demo-Fälle zeigen
select case_id, title from radar.use_cases order by case_id;
