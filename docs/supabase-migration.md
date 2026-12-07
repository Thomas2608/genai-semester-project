# Umzug: Datenbank zu Supabase, Docker auf Andis Server

Ziel: Kein Laptop muss mehr dauerhaft laufen, niemand braucht Tailscale für die DB.

- **Datenbank:** Supabase (gehostetes Postgres 17 mit pgvector, Region eu-west-1).
  Inhalt kommt per Dump von der bisherigen DB `compliance_radar` (Schema `radar`).
- **MCP-Server und n8n:** per `docker compose` auf **Andis Server**.
- **LLM:** API der Hochschule, wird in n8n als Credential eingetragen.
  Ollama fällt weg.

## Zielaufbau

```
Andis Server (docker compose)                          Supabase (Cloud)
┌─────────────────────────────────────────┐
│ n8n  :5678                              │            ┌─────────────────────┐
│  ├─ MCP Client → http://mcp-server:8000/mcp          │ Postgres 17         │
│  └─ LLM-Node  → API der Hochschule ──────┼──► HTTPS   │ + pgvector          │
│ mcp-server ─────── TLS, Session pooler ──┼──────────► │ DB postgres         │
└─────────────────────────────────────────┘            │ Schema radar        │
                                                       └─────────────────────┘
```

Innerhalb von Docker sprechen sich die Container über den Service-Namen an
(`mcp-server`), nicht über `localhost` oder Tailscale-IPs.

## Wer macht was

| Schritt | Wer |
| --- | --- |
| 1. Supabase vorbereiten (Test-Schema weg, pgvector) | erledigt über Claude, nach Michaels Freigabe |
| 2. Dump ziehen | **Andi** auf dem Surface |
| 3. Dump einspielen | Andi |
| 4. Rolle `radar_app` und Rechte | Michael (Supabase SQL Editor) |
| 5. Repo auf Andis Server, `.env`, `docker compose up` | **Andi** |
| 6. n8n-Workflows umziehen, LLM-Credential anlegen | Andi / Oltion |
| 7. Testen, alte DB und Tailscale abschalten | alle |

Zugangsdaten nur per Passwortmanager oder Direktnachricht teilen, nie ins Repo,
nie in Workflow-Exporte.

---

## 1. Supabase vorbereiten

Das Supabase-Projekt existiert schon. Darin lag ein Test-Schema `radar` aus
einem verworfenen Neuaufbau, das mit dem Dump kollidieren würde. Es wird
gelöscht, und pgvector wird ins Schema `public` gelegt, damit der Typ wie auf
Andis Rechner `public.vector` heißt:

```sql
drop schema if exists radar cascade;
alter extension vector set schema public;   -- oder: create extension vector with schema public;
```

Hinweis: Free-Projekte pausieren nach 7 Tagen ohne Aktivität und lassen sich
im Dashboard mit einem Klick wieder starten. Vor der Präsentation kurz prüfen.

## 2. Dump auf dem Surface ziehen (Andi)

Im Ubuntu-Terminal (WSL):

```sh
pg_dump -h 127.0.0.1 -U radar_app -d compliance_radar \
  --schema=radar --no-owner --no-privileges \
  -f radar_dump.sql

grep -c "CREATE TABLE" radar_dump.sql   # erwartet: 5
```

`--no-owner --no-privileges` lässt die lokalen Rollen weg, Rechte kommen in Schritt 4.

## 3. Dump bei Supabase einspielen (Andi)

Im Supabase-Dashboard oben auf **Connect → Session pooler** klicken und Host
und Benutzer kopieren. Der Session Pooler läuft über IPv4; die "Direct
connection" ist im Free Plan nur per IPv6 erreichbar.

```sh
export SUPA="postgresql://postgres.<project-ref>@<pooler-host>:5432/postgres?sslmode=require"

psql "$SUPA" -v ON_ERROR_STOP=1 -f radar_dump.sql
psql "$SUPA" -c "select case_id, title from radar.use_cases order by case_id;"
```

`psql` fragt das Database Password des Supabase-Projekts ab
(Dashboard → Project Settings → Database, dort ggf. zurücksetzen).
Erwartet: `demo-hr-01`, `demo-hr-02` und alles, was seitdem dazukam.

`psql` 16 auf dem Surface kann problemlos auf Postgres 17 bei Supabase schreiben.

## 4. Rolle und Rechte (Michael)

[`db/supabase-roles.sql`](../db/supabase-roles.sql) im Supabase SQL Editor
öffnen, `<PASSWORT_RADAR_APP>` durch ein **neues** Passwort ersetzen und
ausführen. Die Rolle `radar_app` gibt es schon aus dem Test; das Skript setzt
dann nur das Passwort neu und vergibt die Rechte auf das neue Schema.

Beim Pooler ist der Benutzername immer `<rolle>.<project-ref>`,
also `radar_app.<project-ref>`.

Das Schema `radar` wird nicht über die Supabase-REST-API veröffentlicht
(standardmäßig nur `public`), es ist also nur per Postgres-Login erreichbar.

## 5. Stack auf Andis Server starten (Andi)

Voraussetzung: Docker mit Compose-Plugin, Repo geklont.

[`mcp-server/.env.example`](../mcp-server/.env.example) nach `mcp-server/.env`
kopieren und ausfüllen:

```env
MCP_STORAGE=postgres
DB_HOST=<pooler-host aus "Connect">
DB_PORT=5432
DB_NAME=postgres
DB_USER=radar_app.<project-ref>
DB_PASSWORD=<Passwort aus Schritt 4>
DB_SSLMODE=require
```

Dann im Hauptverzeichnis des Repos:

```sh
docker compose up -d --build
docker compose ps
docker compose logs mcp-server
```

Standardmäßig sind MCP-Server und n8n nur auf dem Server selbst erreichbar
(`127.0.0.1`). Wenn das Team die n8n-Oberfläche von außen öffnen soll,
`N8N_BIND=0.0.0.0 docker compose up -d` setzen, aber nur, wenn der Server
hinter VPN, Firewall oder einem HTTPS-Reverse-Proxy steht. n8n ohne HTTPS
offen ins Internet zu stellen ist keine gute Idee.

Die Code-Änderung in `database.py`: `DB_SSLMODE` wird gelesen
(Standard `prefer`) und server-seitige Prepared Statements sind aus, damit
auch der Transaction Pooler (Port 6543) funktionieren würde.

## 6. n8n-Workflows umziehen und LLM anschließen

Falls auf dem Surface schon Workflows in n8n liegen, dort exportieren
(Oberfläche: Workflow öffnen → **… → Download**, oder per CLI):

```sh
docker exec <n8n-container> n8n export:workflow --all --separate --output=/tmp/wf/
docker cp <n8n-container>:/tmp/wf ./n8n-workflows
```

Credentials **nicht** exportieren, die enthalten Passwörter im Klartext.
Auf dem Server die JSON-Dateien nach `n8n/workflows/` legen und importieren:

```sh
docker compose exec n8n n8n import:workflow --separate --input=/workflows/
```

Dann in n8n (beim ersten Start Konto anlegen) die Verbindungen setzen:

| Node | Einstellung |
| --- | --- |
| MCP Client | Endpoint `http://mcp-server:8000/mcp`, Transport *HTTP Streamable* |
| LLM (Hochschul-API) | Credential mit Base-URL und API-Key der Hochschule. Ist die API OpenAI-kompatibel, den **OpenAI**-Credential-Typ nehmen und die Base-URL der Hochschule eintragen |

Alle alten Adressen mit `100.94.97.24`, `*.ts.net`, `localhost:11434` (Ollama) ersetzen.

**Offen: Embeddings.** Für `search_legal_sources` und den Import der
Rechtstexte war bisher Ollama `/api/embed` geplant. Klären, ob die
Hochschul-API auch ein Embedding-Modell anbietet und mit welcher Dimension.
Die Spalte `radar.source_passages.embedding` muss genau diese Dimension haben
(Tabelle ist noch leer, also einfach per `ALTER TABLE` anpassbar).

## 7. Testen und abschalten

1. In n8n oder im MCP Inspector `list_use_cases` aufrufen: Die Demo-Fälle
   müssen aus Supabase kommen.
2. `create_use_case` aufrufen und im Supabase **Table Editor** (Schema `radar`)
   prüfen, dass die Zeile angekommen ist.
3. Einen kompletten n8n-Durchlauf mit dem Hochschul-LLM starten.
4. Erst danach PostgreSQL, n8n und Ollama auf dem Surface stoppen und
   Tailscale Serve entfernen. `radar_dump.sql` als Backup aufheben (nicht ins Repo).

## Fehlerbilder

| Meldung | Ursache |
| --- | --- |
| `schema "radar" already exists` | Schritt 1 noch nicht ausgeführt |
| `type "public.vector" does not exist` | pgvector liegt nicht im Schema `public` (Schritt 1) |
| `Tenant or user not found` | Benutzername ohne `.<project-ref>` |
| `Network is unreachable` / IPv6-Adresse | Direct connection statt Session pooler |
| `SSL connection is required` | `DB_SSLMODE=require` fehlt |
| `password authentication failed` für `radar_app` | Schritt 4 nicht ausgeführt oder altes Test-Passwort |
| `permission denied for schema radar` | Schritt 4 nicht ausgeführt |
| n8n: `ECONNREFUSED 127.0.0.1:8000` | In n8n `localhost` statt `mcp-server` eingetragen |
| `port is already allocated` | Alter Container läuft noch (`docker ps`) |
