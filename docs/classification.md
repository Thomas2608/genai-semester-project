# Einstufung mit Regel-Engine (`classify_use_case`)

Bisher hat das LLM die Risikoklasse selbst bestimmt. Jetzt ist die Arbeit geteilt:

```
 Use-Case ──► LLM: Fakten extrahieren ──► Regel-Engine: Risikoklasse + Pflichten ──► RAG: Wortlaut ──► LLM: Begründung ──► save_assessment
              (ist es ein Sicherheits-      (classify_use_case, deterministisch,        (get_legal_passages)  (ändert die Klasse
               bauteil? Anhang III? ...)     jede Aussage mit Artikel)                                         nicht)
```

- **LLM**: liest Beschreibung und Intake-Antworten und füllt feste Felder
  (`UseCaseFacts`, z. B. `safety_component_or_product`, `annex_iii`,
  `interacts_with_persons`). Unklar = `null`.
- **Regel-Engine** (`mcp-server/classification.py`): gleiche Fakten ergeben immer
  das gleiche Ergebnis. Liefert `risk_level`, Begründungen (`reasons`),
  Pflichten-Checkliste (`obligations` mit Artikel, Adressat und Geltungsbeginn),
  `open_questions` für fehlende Fakten und `complete`.
- **RAG**: lädt den Wortlaut der Begründungs-Artikel (`reason_citations`).
- **Speichern**: `save_assessment` übernimmt die Klasse der Regel-Engine und
  speichert das ganze Ergebnis unter `report.classification`.

## Risikoklassen

| `risk_level` | Bedeutung | Grundlage |
| --- | --- | --- |
| `verboten` | verbotene Praktik | Art. 5 |
| `hoch` | Hochrisiko-KI-System | Art. 6 Abs. 1 + Anhang I, Art. 6 Abs. 2 + Anhang III |
| `begrenzt` | Transparenzpflichten | Art. 50 |
| `minimal` | keine besonderen Pflichten (nur Art. 4 KI-Kompetenz) | |

`save_assessment` nimmt nur diese vier Werte an (englische Synonyme wie
`high` oder `limited` werden umgeschrieben, `unklar` wird abgelehnt).
In der Datenbank sichert das ein Check ab: [`db/classification.sql`](../db/classification.sql).

## Rechtsstand

KI-VO in der Fassung der **VO (EU) 2026/1744** (Digital Omnibus on AI, in Kraft
seit 27.07.2026). Für den Maschinenbau wichtig:

- Die **Maschinenverordnung (EU) 2023/1230** steht jetzt in **Anhang I Abschnitt B**
  (vorher A). KI als Sicherheitsbauteil einer Maschine ist weiter
  Hochrisiko nach Art. 6 Abs. 1, die Anforderungen kommen aber über das
  Maschinenrecht (Art. 2 Abs. 2): notifizierte Stelle nach MVO Anhang I Teil A
  Nr. 5/6 (Sicherheitsfunktionen mit maschinellem Lernen), KI-Anforderungen per
  delegiertem Rechtsakt bis 02.08.2028.
- Fristen: Hochrisiko nach Anhang III ab **02.12.2027**, nach Anhang I ab
  **02.08.2028**. Art. 50 gilt seit 02.08.2026. Neue Verbote Art. 5 Abs. 1
  Buchst. ba/bb (intime Deepfakes, Missbrauchsdarstellungen) seit 02.12.2026.

**Achtung:** Der Text in der RAG-Datenbank ist der Originaltext von 2024. Dort
steht die Maschinenrichtlinie noch in Anhang I Abschnitt A. Bei Abweichungen
gilt die Regel-Engine; das steht auch im Prompt des Begründungs-LLM.

Quellen zum Omnibus (Sekundärquellen, Stand Dez. 2026):
[DLA Piper](https://www.dlapiper.com/en/insights/publications/law-in-tech/2026/digital-omnibus-on-ai),
[AI Act Explorer](https://artificialintelligenceact.eu/ai-act-explorer/digital-omnibus/).
Vor der Präsentation gegen den Amtsblatt-Text prüfen.

## Was die Regel-Engine (noch) nicht abdeckt

- GPAI-Modelle (Art. 51 ff.): Pflichten liegen beim Modellanbieter.
- Ausnahmen bei Art. 5 Abs. 1 Buchst. h (Strafverfolgung) nur als Hinweis.
- DSGVO, Produkthaftung, Betriebsverfassungsgesetz nur als Hinweis.

## Demo-Use-Cases (Maschinenbau, fiktiv)

| ID | Use-Case | erwartet |
| --- | --- | --- |
| `demo-mb-01` | KI-Personenerkennung als Sicherheitsfunktion in Roboterzelle | `hoch` (Art. 6 Abs. 1, Maschinenverordnung) |
| `demo-mb-02` | Predictive Maintenance mit Chat-Assistent für Servicetechniker | `begrenzt` (Art. 50 Abs. 1, 2) |
| `demo-mb-03` | Optische Qualitätsprüfung von Frästeilen per Kamera | `minimal` |

Quelle ist [`mcp-server/demo_use_cases.py`](../mcp-server/demo_use_cases.py).
In die Datenbank kommen sie mit [`db/seed-maschinenbau.sql`](../db/seed-maschinenbau.sql)
(Supabase SQL Editor) oder `docker compose run --rm mcp-server python seed_demo_use_cases.py`.
Im Speicher-Modus (`MCP_STORAGE=memory`) sind sie automatisch da.

## Einrichten (Andi)

1. Supabase **SQL Editor**: [`db/classification.sql`](../db/classification.sql) ausführen,
   dann [`db/seed-maschinenbau.sql`](../db/seed-maschinenbau.sql).
   **Nicht** `db/rag-schema.sql` auf der bestehenden Datenbank „Gen-AI“ ausführen:
   Es würde die feste Vektorlänge (1024) entfernen und einen Vektor-Index löschen.
2. Auf dem Server: `git pull`, dann `docker compose up -d --build`.
3. n8n: **Import from File** → `n8n/workflows/compliance-radar-classification-v1.json`.
   In **beiden** LLM-Knoten („LLM – Fakten“ und „LLM – Begründung“) das
   Gemini-Credential wählen (Typ *OpenAI*, Modell `gemini-2.5-flash` ist
   vorbelegt; Modell ändern: auch `model_name` im Knoten **Eingabe**). Der alte Workflow
   „RAG-Prüfung v1“ kann gelöscht werden.
4. **Execute workflow** mit `use_case_id` = `demo-mb-01`, dann `demo-mb-02`,
   `demo-mb-03`. Erwartet: `hoch`, `begrenzt`, `minimal`. Weicht es ab, im
   Knoten **Fakten prüfen** nachsehen, welche Fakten das LLM geliefert hat.

## Test ohne n8n

MCP Inspector → Tool `classify_use_case` mit z. B.

```json
{"facts": {"is_ai_system": true, "role": "deployer", "annex_iii": ["4a"]}}
```

→ `hoch`, Pflichten nach Art. 26, `open_questions` für alle nicht angegebenen Fakten.

Unit-Tests: `cd mcp-server && python -m unittest discover -s tests`

## Web-Formular

Dieselbe Prüfung als Webseite für das Team: [formular.md](formular.md).
