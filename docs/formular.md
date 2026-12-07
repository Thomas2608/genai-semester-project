# Web-Formular für die KI-Vorprüfung (n8n)

Eine Webseite, auf der jemand seinen KI-Use-Case beschreibt und nach etwa einer
Minute eine Ergebnisseite bekommt: Risikoklasse groß und farbig, Begründung,
Pflichten-Checkliste mit Artikeln und Fristen, offene Fragen. Alles läuft in
n8n, ohne eigene Webseite.

```
Formular ──► Use-Case anlegen ──► LLM: Fakten ──► Regel-Engine ──► Wortlaut (RAG) ──► LLM: Begründung ──► speichern ──► Ergebnisseite
(Form Trigger)  (create_use_case)                 (classify_use_case)  (get_legal_passages)               (save_assessment)  (Form Ending)
```

Datei: [`n8n/workflows/compliance-radar-form-v1.json`](../n8n/workflows/compliance-radar-form-v1.json).
Ablauf der Einstufung: [classification.md](classification.md).

## Formularfelder

Firma, Name des Use-Cases, Abteilung, Beschreibung (Pflicht), Rolle
(Anbieter/Betreiber/Beides/Weiß nicht), Sicherheitsfunktion (Ja/Nein/Weiß nicht),
Chatbot oder generierte Inhalte (Ja/Nein/Weiß nicht), Betroffene (optional).
Die Antworten werden beim Use-Case unter `intake_answers` gespeichert. Die Rolle
aus dem Formular überschreibt, was das LLM dazu vermutet.

## Einrichten (Andi)

1. Auf dem Server: `git pull`, dann in `.env` im Hauptordner (oder beim Start)
   die öffentliche Adresse von n8n setzen, z. B.

   ```sh
   N8N_PUBLIC_URL=https://n8n.example.de/ docker compose up -d --build
   ```

   Ohne `N8N_PUBLIC_URL` zeigt das Formular nach dem Absenden einen Fehler, weil
   es auf `localhost` weiterleitet.
2. n8n → **Workflows** → **Import from File** →
   `n8n/workflows/compliance-radar-form-v1.json`.
3. In den Knoten **LLM – Fakten** und **LLM – Begründung** das Gemini-Credential
   wählen (Typ *OpenAI*, Base-URL
   `https://generativelanguage.googleapis.com/v1beta/openai`, Modell
   `gemini-2.5-flash`). Der Modellname steht schon drin. Den API-Key nur im
   Credential eintragen, nie in den Workflow oder ins Repo.
4. Oben rechts **Publish** (Workflow aktivieren).
5. Knoten **Formular** öffnen → **Production URL** kopieren, z. B.
   `https://n8n.example.de/form/ki-pruefung`. Diese Adresse ans Team schicken.

Zum Ausprobieren ohne Veröffentlichen: im Knoten **Formular** auf
**Execute step** klicken, dann öffnet sich die Test-Adresse.

**Sicherheit:** Das Formular ist ohne Login erreichbar, sobald n8n öffentlich
ist, und jeder Aufruf kostet LLM-Tokens. Für die Präsentation reicht das; sonst
im Knoten **Formular** unter *Authentication* „Basic Auth“ setzen oder n8n nur
im VPN betreiben.

## Getestet

Lokal mit n8n 2.49.9 (gleiche Version wie in `compose.yaml`), MCP-Server im
Speicher-Modus und einem Test-LLM, das feste Antworten gibt (kein echter
API-Key): Formular absenden → Workflow läuft durch → Ergebnisseite zeigt
`HOCH` für die Roboterzelle mit Pflichten-Checkliste. Ohne Datenbank fehlt nur
der Gesetzeswortlaut; der Workflow läuft trotzdem weiter. Mit echtem Gemini und
Supabase noch nicht getestet.

## Workflows neu erzeugen

Die JSON-Dateien werden aus [`n8n/build_workflows.py`](../n8n/build_workflows.py)
erzeugt (der Prompt kommt aus dem Fakten-Schema der Regel-Engine). Nach
Änderungen an der Regel-Engine:

```sh
docker compose run --rm --user root -v ./n8n:/n8n mcp-server python /n8n/build_workflows.py
```

Danach den Workflow in n8n neu importieren (Credentials neu zuordnen).
