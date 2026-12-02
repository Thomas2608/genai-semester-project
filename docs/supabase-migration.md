# Datenbank von Andis Surface zu Supabase umziehen

Ziel: Die PostgreSQL-Datenbank `compliance_radar` (Schema `radar`, mit pgvector)
läuft künftig gehostet bei Supabase. Andis Surface muss dafür nicht mehr laufen
und für die Datenbank braucht niemand mehr Tailscale.

Aufwand: etwa 30 bis 60 Minuten. Die Datenbank ist klein (zwei Demo-Fälle,
die übrigen Tabellen sind leer). Supabase ist normales PostgreSQL und hat
pgvector eingebaut. Am MCP-Server ändern sich nur Umgebungsvariablen.
Die Tabellen und Abfragen bleiben unverändert.

Wer macht was:

| Schritt | Wer |
| --- | --- |
| 1. Supabase-Projekt anlegen, Team einladen | eine Person (Account-Inhaber) |
| 2. pgvector aktivieren | Account-Inhaber |
| 3. Dump ziehen | **Andi** auf dem Surface |
| 4. Dump einspielen | Andi (oder wer den Dump bekommt) |
| 5. Rollen und Rechte anlegen | Account-Inhaber |
| 6. MCP-Server umstellen | **Oltion** (Docker) |
| 7. Testen, Surface/Tailscale abschalten | alle |

Zugangsdaten nur per Passwortmanager oder Direktnachricht teilen, nie ins Repo,
nie in Workflow-Exporte.

---

## 1. Supabase-Projekt anlegen

1. Auf <https://supabase.com> registrieren (Free Plan reicht).
2. **New project**: Name z. B. `compliance-radar`, Region **Central EU (Frankfurt)**.
3. Ein starkes **Database Password** vergeben und sicher speichern
   (das ist das Passwort der Rolle `postgres`).
4. Optional: Teammitglieder unter **Organization → Team** einladen.

Hinweis: Free-Projekte werden nach 7 Tagen ohne Aktivität pausiert und lassen
sich im Dashboard mit einem Klick wieder starten. Vor der Präsentation kurz prüfen.

## 2. pgvector aktivieren

Im Supabase **SQL Editor** ausführen:

```sql
create extension if not exists vector with schema public;
```

Absichtlich im Schema `public`: So heißt der Typ wie auf Andis Rechner
`public.vector`, und der Dump lässt sich ohne Anpassung einspielen.
(Der Supabase-Advisor zeigt dazu eine Warnung, die für dieses Projekt egal ist.)

## 3. Dump auf dem Surface ziehen (Andi)

Im Ubuntu-Terminal (WSL) auf dem Surface:

```sh
pg_dump -h 127.0.0.1 -U radar_app -d compliance_radar \
  --schema=radar --no-owner --no-privileges \
  -f radar_dump.sql
```

- `--schema=radar` nimmt nur das Projektschema mit, nicht die Extension selbst
  (die ist in Schritt 2 schon angelegt).
- `--no-owner --no-privileges` lässt die lokalen Rollen weg. Rechte werden in
  Schritt 5 neu vergeben.

Kurz prüfen:

```sh
grep -c "CREATE TABLE" radar_dump.sql   # erwartet: 5
grep -n "vector(" radar_dump.sql        # Embedding-Spalte
```

## 4. Dump bei Supabase einspielen

Im Supabase-Dashboard oben auf **Connect** klicken und unter **Session pooler**
die Verbindungsdaten kopieren. Der Session Pooler funktioniert über IPv4
(die "Direct connection" ist im Free Plan nur per IPv6 erreichbar, was mit
WSL und Docker oft nicht klappt).

```sh
export SUPA="postgresql://postgres.<project-ref>@<pooler-host>:5432/postgres?sslmode=require"

psql "$SUPA" -v ON_ERROR_STOP=1 -f radar_dump.sql
```

`psql` fragt das Database Password aus Schritt 1 ab. Danach:

```sh
psql "$SUPA" -c "select case_id, title from radar.use_cases order by case_id;"
```

Erwartet: `demo-hr-01`, `demo-hr-02` (plus alles, was seit dem 26.11. dazukam).

## 5. Rollen und Rechte

[`db/supabase-roles.sql`](../db/supabase-roles.sql) im SQL Editor öffnen,
Passwort-Platzhalter ersetzen und ausführen. Die Datei legt die Rolle
`radar_app` für den MCP-Server an und gibt ihr Lese- und Schreibrechte auf
`radar`. Persönliche Konten für Thomas, Micha und Oltion sind darin
auskommentiert vorbereitet.

Wichtig beim Pooler: Der Benutzername ist immer `<rolle>.<project-ref>`,
also z. B. `radar_app.abcdefghijklmnop`.

Das Schema `radar` wird nicht über die Supabase-REST-API veröffentlicht
(standardmäßig nur `public`). Die Tabellen sind also nur per Postgres-Login erreichbar.

## 6. MCP-Server umstellen (Oltion)

[`mcp-server/.env.example`](../mcp-server/.env.example) nach `mcp-server/.env`
kopieren und ausfüllen:

```env
MCP_STORAGE=postgres
DB_HOST=<pooler-host aus "Connect">
DB_PORT=5432
DB_NAME=postgres
DB_USER=radar_app.<project-ref>
DB_PASSWORD=<Passwort von radar_app>
DB_SSLMODE=require
```

Neu bauen und starten:

```sh
cd mcp-server
docker build -t compliance-radar-mcp .
docker run -d --name compliance-radar-mcp --env-file .env -p 8000:8000 compliance-radar-mcp
```

Läuft der Container schon, vorher `docker rm -f compliance-radar-mcp`.

Die Code-Änderung in `database.py` ist klein: `DB_SSLMODE` wird gelesen
(Standard `prefer`, damit die alte Verbindung weiter geht) und
server-seitige Prepared Statements sind aus, damit auch der
Transaction Pooler (Port 6543) funktionieren würde.

## 7. Testen und abschalten

1. Im MCP Inspector oder in n8n `list_use_cases` aufrufen: Die Demo-Fälle
   müssen aus Supabase kommen.
2. Einmal `create_use_case` aufrufen und im Supabase **Table Editor**
   (Schema `radar`) prüfen, dass die Zeile angekommen ist.
3. Erst danach: Andi kann PostgreSQL auf dem Surface stoppen und
   Tailscale Serve für Port 5432 entfernen. Den Dump `radar_dump.sql` als
   Backup aufheben (nicht ins Repo).

Was nicht mit umzieht: n8n und Ollama laufen weiterhin dort, wo sie gerade
laufen. Diese Anleitung betrifft nur die Datenbank.

## Fehlerbilder

| Meldung | Ursache |
| --- | --- |
| `type "public.vector" does not exist` | Schritt 2 vergessen oder Extension in anderem Schema angelegt |
| `Tenant or user not found` | Benutzername ohne `.<project-ref>` |
| `Network is unreachable` / IPv6-Adresse | Direct connection statt Session pooler benutzt |
| `SSL connection is required` / `no pg_hba.conf entry` | `DB_SSLMODE=require` fehlt |
| `permission denied for schema radar` | Schritt 5 nicht ausgeführt |
| `prepared statement ... already exists` | Transaction Pooler mit altem Code, neuen Stand von `database.py` verwenden |
