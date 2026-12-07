# Compliance Radar auf Hetzner

Stand des Formular-Smoke-Tests: 6. Dezember 2026.

Das bestehende n8n auf Hetzner nimmt den Use Case entgegen. Es ruft den
Container `compliance-radar-mcp` per HTTP Streamable im gemeinsamen Docker-Netz
auf. Der MCP liest und schreibt im Schema `radar` des Supabase-Projekts
**Gen-AI**. Die beiden LLM-Knoten in n8n verwenden Gemini.

## MCP und Datenbankzugriff

1. Im bestehenden Hetzner-Deployment nur den MCP-Dienst aktualisieren.
   Die Compose-Datei im Repo definiert zusätzlich eine eigene n8n-Instanz.
2. Die [SQL-Berechtigungen](../db/hetzner-demo-permissions.sql) als
   Datenbank-Admin anwenden. Die Rolle `radar_mcp_reader` bleibt lesend.
   Kein RAG-Schema neu anlegen und einen bereits erfolgten AI-Act-Import
   nicht wiederholen.
3. Das Passwort für eine neu angelegte Rolle im interaktiven PostgreSQL-Client
   als Admin setzen. Den folgenden Block am `psql`-Prompt ausführen.

   ```text
   SET password_encryption = 'scram-sha-256';
   \password radar_app
   ```

4. Den Session Pooler aus **Supabase → Connect** nutzen. Der Login hat die Form
   `radar_app.<project-ref>`. Pooler-Host, Port, Datenbankname und
   `DB_SSLMODE=require` in der privaten MCP-Konfiguration hinterlegen.
   Für RAG gelten die Einstellungen des eingesetzten Code-Stands. Der
   Team-Branch nutzt standardmäßig die native Gemini-API mit
   `EMBED_PROVIDER=gemini`, `EMBED_MODEL=gemini-embedding-001` und
   `EMBED_DIMENSIONS=1024`. Import und Suche müssen dasselbe Modell und
   dieselbe Dimension verwenden. [Vorlage](../mcp-server/.env.example)
5. Den MCP mit den neuen Zugangsdaten neu erstellen. Beim Test blieb
   `compliance-radar-mcp` der Name des aktiven Containers. Der vorige
   Container wurde gestoppt und unter einem Backup-Namen behalten.
   Port 8000 bleibt im Docker-Netz. n8n muss dasselbe Netz nutzen.
   Zugangsdaten bleiben in der privaten Laufzeitkonfiguration, n8n-Credentials
   oder dem Passwortmanager.

Die Datenbankrolle des laufenden Containers lässt sich ohne Ausgabe von
Zugangsdaten prüfen. Erwartet ist `radar_app`.

```bash
docker exec compliance-radar-mcp python -c '
from database import get_connection
with get_connection() as conn:
    print(conn.execute("SELECT current_user").fetchone())
'
```

## n8n-Formular

Den [Formular-Workflow](../n8n/workflows/compliance-radar-form-v1.json) in
das bestehende n8n importieren. In **Use-Case anlegen**,
**Einstufen (Regel-Engine)**, **Wortlaut laden (RAG)** und
**Prüfung speichern** auf diesem Deployment
`http://compliance-radar-mcp:8000/mcp` einstellen.
Der Repo-Standard `http://mcp-server:8000/mcp` ist der Dienstname der
mitgelieferten Compose-Umgebung.

In **LLM – Fakten** und **LLM – Begründung** das n8n-Credential vom Typ
OpenAI mit Gemini-Key und der Base URL
`https://generativelanguage.googleapis.com/v1beta/openai` auswählen.
Modell-ID ist `gemini-2.5-flash`. **Use Responses API** bleibt aus.
Mit der Test-URL des Formular-Knotens beginnen. Die Produktionseinrichtung
steht in [formular.md](formular.md).

## Smoke-Test und offene Prüfung

| Feld | Testwert |
| --- | --- |
| Firma | Muster GmbH |
| Use Case | Roboterzelle mit KI-Sicherheitsfunktion |
| Abteilung | Produktion |
| Rolle | Anbieter |
| Sicherheitsfunktion | Ja |
| Direkte Interaktion oder generative Inhalte | Nein |
| Betroffene | Bedien- und Wartungspersonal |

Testannahme: Ein Kamerasystem mit maschinellem Lernen erkennt Personen im
Gefahrenbereich und löst automatisch einen Sicherheitsstopp aus. Für diese
Sicherheitsfunktion ist im Testfall eine Konformitätsbewertung durch eine
benannte Stelle vorgeschrieben. Der Fall beschreibt eine Anwesenheitserkennung
und enthält keine Angaben zu einem biometrischen Identitätsabgleich.

**Beobachtet:** Die Ergebnisseite wurde erzeugt und zeigte die erwartete
Gesamtklasse **HOCH**. Die Ausgabe führte zugleich biometrische
Fernidentifizierung als zusätzlichen Grund auf. Im Hinweis darunter steht,
dass die extrahierten Fakten biometrische Fernidentifizierung verneinen.
Den Widerspruch in der n8n-Ausführung bei **Fakten prüfen** und
**Einstufen (Regel-Engine)** mit
`remote_biometric_identification` und `annex_iii` nachvollziehen.
Die fachliche Begründung und die abgeleiteten Pflichten sind damit für
diesen Lauf noch nicht abgenommen.

Separat prüfen: Der Knoten **Prüfung speichern** liefert eine Prüflauf-ID,
und **Wortlaut laden (RAG)** liefert tatsächlich Passagen-IDs und
Gesetzeswortlaut. Die Ergebnisseite allein belegt beides nicht. Die
Chat-Anbindung ist noch offen.

| Fehler im Test | Ursache und Lösung |
| --- | --- |
| `fetch failed` bei **Use-Case anlegen** | MCP-Hostname der Vorlage passte nicht zum vorhandenen Docker-Container. MCP-URL im Workflow angepasst. |
| `permission denied for table use_cases` | Der MCP war als `radar_mcp_reader` verbunden. Die Rolle `radar_app` hat die erforderlichen Tabellenrechte. |
| `unsupported or invalid secret format` | Bei der ersten Prüfung war für `radar_app` noch kein Passwort gesetzt. Nach dem Setzen per `psql` meldete der Verbindungstest `radar_app`. |
