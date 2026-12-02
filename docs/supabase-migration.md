# Umzug: Datenbank zu Supabase, Rest auf Oltions Laptop

Ziel: Andis Surface und Tailscale werden nicht mehr gebraucht.

- Die PostgreSQL-Datenbank `compliance_radar` (Schema `radar`, mit pgvector)
  läuft gehostet bei **Supabase**.
- **MCP-Server, n8n und Ollama** laufen zusammen per `docker compose` auf
  **Oltions Laptop**. Für die Demo muss nur dieser Laptop dabei sein
  (mit Internet, weil die DB in der Cloud liegt).

## Zielaufbau

```
Oltions Laptop (docker compose)                      Supabase (Cloud, Frankfurt)
┌──────────────────────────────────────────┐
│ n8n          http://localhost:5678       │
│   ├─ MCP Client → http://mcp-server:8000/mcp        ┌──────────────────────┐
│   └─ Ollama     → http://ollama:11434    │          │ Postgres + pgvector  │
│ mcp-server  ─────────── TLS, Session pooler ──────► │ DB postgres          │
│ ollama (qwen3:4b + Embedding-Modell)     │          │ Schema radar         │
└──────────────────────────────────────────┘          └──────────────────────┘
```

Innerhalb von Docker sprechen sich die Container über ihre Service-Namen an
(`mcp-server`, `ollama`), nicht über `localhost` oder Tailscale-IPs.
Die Ports sind nur auf dem Laptop selbst offen (`127.0.0.1`).

Aufwand: etwa 1 bis 2 Stunden insgesamt (DB 30 bis 60 Minuten, Rest
hauptsächlich Modell-Download und Workflows neu verbinden). Die Datenbank ist klein (zwei Demo-Fälle,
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
| 6. Stack auf Oltions Laptop starten (MCP, n8n, Ollama) | **Oltion** |
| 7. n8n-Workflows von Andis n8n exportieren | **Andi** |
| 8. Workflows importieren, Credentials neu anlegen | **Oltion** |
| 9. Testen, Surface/Tailscale abschalten | alle |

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

## 6. Stack auf Oltions Laptop starten (Oltion)

Voraussetzung: Docker Desktop läuft, Repo ist geklont, Branch mit dieser
Anleitung ausgecheckt.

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

Dann im Hauptverzeichnis des Repos:

```sh
docker compose up -d --build
docker compose ps
```

Einen evtl. schon laufenden einzelnen MCP-Container vorher stoppen
(`docker ps`, dann `docker rm -f <name>`), sonst ist Port 8000 belegt.
Ebenso eine alte n8n-Instanz auf Port 5678.

Modelle einmalig in den Ollama-Container laden (einige GB, dauert):

```sh
docker compose exec ollama ollama pull qwen3:4b
docker compose exec ollama ollama pull <Embedding-Modell, z. B. bge-m3>
docker compose exec ollama ollama list
```

Das Embedding-Modell muss dasselbe sein, mit dem die Passagen importiert
werden, und seine Dimension muss zur Spalte `vector(N)` passen.
Die Modelle bleiben im Volume `ollama_models` und überleben Neustarts.

Leistung: Ohne GPU läuft Ollama in Docker nur auf der CPU. `qwen3:4b` geht
damit, ist aber langsam. Mit NVIDIA-GPU den `deploy`-Block in
[`compose.yaml`](../compose.yaml) einkommentieren. Auf einem Mac hat Docker
keinen GPU-Zugriff: Dort besser die normale Ollama-App installieren, den
`ollama`-Service in `compose.yaml` auskommentieren und in n8n
`http://host.docker.internal:11434` als Ollama-URL eintragen.

Die Code-Änderung in `database.py` ist klein: `DB_SSLMODE` wird gelesen
(Standard `prefer`, damit die alte Verbindung weiter geht) und
server-seitige Prepared Statements sind aus, damit auch der
Transaction Pooler (Port 6543) funktionieren würde.

## 7. n8n-Workflows exportieren (Andi)

Am einfachsten in der n8n-Oberfläche: jeden Workflow öffnen, oben rechts
**… → Download**. Oder alle auf einmal per CLI im n8n-Container auf dem Surface:

```sh
docker ps                                   # Namen des n8n-Containers ablesen
docker exec <n8n-container> n8n export:workflow --all --separate --output=/tmp/wf/
docker cp <n8n-container>:/tmp/wf ./n8n-workflows
```

Die JSON-Dateien an Oltion schicken. **Credentials nicht exportieren**
(also kein `export:credentials --decrypted`): Die enthalten Passwörter im
Klartext und werden auf Oltions Seite einfach neu angelegt. Vor einem Commit
ins Repo die Dateien auf Tokens, Passwörter und Tailscale-Adressen prüfen.

## 8. Workflows importieren und neu verbinden (Oltion)

Die exportierten Dateien nach `n8n/workflows/` im Repo legen (der Ordner ist
in den n8n-Container nach `/workflows` eingebunden), dann:

```sh
docker compose exec n8n n8n import:workflow --separate --input=/workflows/
```

Oder in der Oberfläche **… → Import from File**. Danach
<http://localhost:5678> öffnen (beim ersten Start lokales n8n-Konto anlegen)
und in jedem Workflow die Verbindungen anpassen:

| Node | Neue Einstellung |
| --- | --- |
| MCP Client | Endpoint `http://mcp-server:8000/mcp`, Transport *HTTP Streamable* |
| Ollama (Credential / Base URL) | `http://ollama:11434` |
| Postgres-Node, falls einer direkt auf die DB geht | Credential mit Supabase-Pooler-Daten, SSL an |

Alle alten Adressen mit `100.94.97.24`, `*.ts.net` oder `localhost` ersetzen.

## 9. Testen und abschalten

1. Im MCP Inspector (`http://localhost:8000/mcp`) oder in n8n
   `list_use_cases` aufrufen: Die Demo-Fälle müssen aus Supabase kommen.
2. Einmal `create_use_case` aufrufen und im Supabase **Table Editor**
   (Schema `radar`) prüfen, dass die Zeile angekommen ist.
3. Einen kompletten n8n-Durchlauf starten (Fall holen, Ollama, Assessment speichern).
4. Testweise Tailscale auf Oltions Laptop beenden und Schritt 3 wiederholen.
   Klappt es, hängt nichts mehr an Andis Rechner.
5. Erst danach: Andi kann PostgreSQL, n8n und Ollama auf dem Surface stoppen
   und Tailscale Serve entfernen. Den Dump `radar_dump.sql` als
   Backup aufheben (nicht ins Repo).

## Fehlerbilder

| Meldung | Ursache |
| --- | --- |
| `type "public.vector" does not exist` | Schritt 2 vergessen oder Extension in anderem Schema angelegt |
| `Tenant or user not found` | Benutzername ohne `.<project-ref>` |
| `Network is unreachable` / IPv6-Adresse | Direct connection statt Session pooler benutzt |
| `SSL connection is required` / `no pg_hba.conf entry` | `DB_SSLMODE=require` fehlt |
| `permission denied for schema radar` | Schritt 5 nicht ausgeführt |
| `prepared statement ... already exists` | Transaction Pooler mit altem Code, neuen Stand von `database.py` verwenden |
| n8n: `ECONNREFUSED 127.0.0.1:8000` | In n8n `localhost` statt `mcp-server` eingetragen |
| n8n: Ollama-Timeout | Modell noch nicht gepullt oder CPU zu langsam, Timeout im Node erhöhen |
| `port is already allocated` | Alter MCP- oder n8n-Container läuft noch |
