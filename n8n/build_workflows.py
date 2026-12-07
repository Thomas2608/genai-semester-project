"""Erzeugt die n8n-Workflows aus einer Quelle.

  docker compose run --rm --user root -v ./n8n:/n8n mcp-server python /n8n/build_workflows.py
  (oder lokal: python n8n/build_workflows.py)

Warum ein Skript: Der Prompt für die Fakten-Extraktion wird aus dem
Pydantic-Modell UseCaseFacts (mcp-server/classification.py) erzeugt. Kommt dort
ein Feld dazu, einfach dieses Skript neu laufen lassen. Nicht die JSON-Dateien
von Hand ändern, sonst gehen Änderungen beim nächsten Lauf verloren
(oder hier mit nachziehen).

Erzeugt:
  workflows/compliance-radar-classification-v1.json  (manuell, Use-Case per ID)
  workflows/compliance-radar-form-v1.json            (Web-Formular + Ergebnisseite)
"""

import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
for candidate in (HERE.parent / "mcp-server", Path("/app")):
    if (candidate / "classification.py").exists():
        sys.path.insert(0, str(candidate))
        break

from classification import FACT_FIELDS, UseCaseFacts  # noqa: E402

MCP = "http://mcp-server:8000/mcp"
MODEL = "gemini-2.5-flash"


def nid(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "radar-classification/" + name))


# PROMPT AUS DEM SCHEMA ------------------------------------------------------------

def _field_list() -> str:
    schema = UseCaseFacts.model_json_schema()

    def types(p):
        if "anyOf" in p:
            return [t for a in p["anyOf"] for t in types(a)]
        if "$ref" in p:
            return types(schema["$defs"][p["$ref"].split("/")[-1]])
        if "enum" in p:
            return ["|".join(json.dumps(v) for v in p["enum"])]
        if p.get("type") == "array":
            return ["Liste aus " + "".join(types(p["items"]))]
        if "type" in p:
            return [{"boolean": "true/false", "null": "null",
                     "string": "Text"}.get(p["type"], p["type"])]
        return []

    return "\n".join(
        f"- {name} ({', '.join(types(prop))}): {prop.get('description', '')}"
        for name, prop in schema["properties"].items()
    )


FACTS_SYSTEM = (
    "Du extrahierst Fakten zu einem KI-Use-Case für eine Vorprüfung nach der "
    "KI-Verordnung (EU) 2024/1689. Du stufst NICHT ein; das macht danach eine "
    "feste Regel-Engine.\n\n"
    "Regeln:\n"
    "- Nutze nur, was in Beschreibung und Intake-Antworten steht. Nichts erfinden.\n"
    "- Ist etwas eindeutig nicht der Fall, setze false bzw. eine leere Liste. "
    "Ist es unklar, setze null.\n"
    "- Nutze genau die Feldnamen und erlaubten Werte unten.\n"
    "- Antworte NUR mit einem JSON-Objekt ohne weiteren Text. Es hat zwei "
    "Schlüssel: \"facts\" (Objekt: Feldname -> Wert) und \"begruendung\" "
    "(Objekt: Feldname -> kurzer Beleg aus dem Text).\n\n"
    "Felder:\n" + _field_list()
)

REASON_SYSTEM = (
    "Du schreibst die Begründung zu einer Vorprüfung nach der KI-Verordnung "
    "(EU) 2024/1689 für einen Maschinenbauer. Die Risikoklasse und die "
    "Pflichten hat eine feste Regel-Engine bestimmt; du änderst sie NICHT. "
    "Du erstellst kein Rechtsgutachten; ein Mensch prüft das Ergebnis.\n\n"
    "Regeln:\n"
    "- Erkläre in 3 bis 6 kurzen Sätzen, warum die Regel-Engine zu diesem "
    "Ergebnis kommt, und belege jeden Satz mit dem Wortlaut der mitgelieferten "
    "Passagen.\n"
    "- Zitiere nur citation_label und passage_id aus den Passagen. Gibt es "
    "keine Passagen, stütze dich auf die Zitate der Regel-Engine.\n"
    "- Weise auf Fakten hin, die im Use-Case widersprüchlich oder dünn belegt "
    "sind.\n"
    "- Hinweis: Die Passagen sind der Originaltext von 2024. Die Regel-Engine "
    "nutzt den Stand nach VO (EU) 2026/1744 (z. B. Maschinen jetzt Anhang I "
    "Abschnitt B, neue Fristen). Bei Abweichungen gilt die Regel-Engine.\n"
    "- Antworte NUR mit einem JSON-Objekt ohne weiteren Text, mit den "
    "Schlüsseln \"begruendung\" (Liste kurzer Sätze mit Zitat), "
    "\"passage_ids\" (Liste der genutzten passage_id-Zahlen) und \"zweifel\" "
    "(Liste, kann leer sein)."
)

# JAVASCRIPT-BAUSTEINE -------------------------------------------------------------

MCP_RESULT = """// Ergebnis eines MCP-Aufrufs auslesen (Text-JSON oder structuredContent)
function mcpResult(json) {
  if (json.error) throw new Error('MCP-Fehler: ' + JSON.stringify(json.error));
  if (json.structuredContent) return json.structuredContent.result ?? json.structuredContent;
  const text = json.content?.find(c => c.type === 'text')?.text;
  if (json.isError) throw new Error('MCP-Fehler: ' + text);
  return typeof text === 'string' ? JSON.parse(text) : text;
}
"""

PARSE_LLM = """// JSON aus einer LLM-Antwort holen (auch mit ```json ... ```)
function parseLlmJson(raw) {
  const s = String(raw ?? '');
  try {
    return JSON.parse(s.slice(s.indexOf('{'), s.lastIndexOf('}') + 1));
  } catch (e) {
    throw new Error('LLM hat kein gültiges JSON geliefert: ' + s.slice(0, 300));
  }
}
"""

JS_PREPARE = MCP_RESULT + """
const useCase = mcpResult($input.first().json);
return [{ json: { use_case: useCase, use_case_text: JSON.stringify(useCase, null, 2) } }];
"""

JS_CHECK_FACTS = PARSE_LLM + f"""
const ALLOWED = new Set({json.dumps(list(FACT_FIELDS))});
const answer = parseLlmJson($input.first().json.text);
const raw = answer.facts ?? answer;
const facts = {{}};
const ignored = [];
for (const [key, value] of Object.entries(raw)) {{
  if (ALLOWED.has(key)) facts[key] = value; else ignored.push(key);
}}
// Rolle aus dem Formular (falls vorhanden) geht vor
const ROLES = {{ 'Anbieter': 'provider', 'Betreiber': 'deployer', 'Beides': 'both' }};
const formRole = ROLES[String($('Eingabe').first().json.rolle ?? '').split(' ')[0]];
if (formRole) facts.role = formRole;
const useCase = $('Use-Case aufbereiten').first().json.use_case;
return [{{ json: {{ use_case: useCase, facts, fakten_belege: answer.begruendung ?? {{}}, ignorierte_felder: ignored }} }}];
"""

JS_READ_RESULT = MCP_RESULT + """
return [{ json: { classification: mcpResult($input.first().json) } }];
"""

JS_CONTEXT = MCP_RESULT + """
const classification = $('Ergebnis lesen').first().json.classification;
// RAG ist optional: Ohne Datenbank (MCP_STORAGE=memory) läuft es ohne Wortlaut weiter
let wording = { results: [], missing: classification.reason_citations };
let ragError = null;
try { wording = mcpResult($input.first().json); } catch (e) { ragError = e.message; }
const passages = (wording.results ?? []).flatMap(r => r.passages);
const context = passages.map(p =>
  `[passage_id=${p.passage_id}] ${p.citation_label} – ${p.heading ?? ''}\\n${p.text}`
).join('\\n\\n---\\n\\n');
const facts = $('Fakten prüfen').first().json;
return [{ json: {
  use_case: facts.use_case,
  facts: facts.facts,
  classification,
  classification_text: JSON.stringify({
    risk_level: classification.risk_level, reasons: classification.reasons,
    obligations: classification.obligations, open_questions: classification.open_questions,
    notes: classification.notes }, null, 2),
  context: context || '(kein Wortlaut verfügbar)',
  passage_ids: passages.map(p => p.passage_id),
  fehlende_zitate: wording.missing ?? [],
  rag_fehler: ragError,
} }];
"""

JS_CHECK_ANSWER = PARSE_LLM + """
const answer = parseLlmJson($input.first().json.text);
const ctx = $('Kontext bauen').first().json;
const settings = $('Eingabe').first().json;
const c = ctx.classification;
const allowed = new Set(ctx.passage_ids);
// Nur Quellen übernehmen, die wirklich geladen wurden (keine erfundenen Zitate)
const cited = (answer.passage_ids ?? []).map(Number);
const passageIds = [...new Set([...ctx.passage_ids, ...cited.filter(id => allowed.has(id))])];
const findings = [
  ...c.reasons.map(r => `${r.text} (${r.citation})`),
  ...(answer.begruendung ?? []),
  ...c.obligations.map(o => `Pflicht (${o.addressee}, ab ${o.applies_from}): ${o.obligation} (${o.citation})`),
  ...c.open_questions.map(q => `Offene Frage: ${q}`),
  ...(answer.zweifel ?? []).map(z => `Zweifel: ${z}`),
];
return [{ json: {
  use_case_id: ctx.use_case.id,
  risk_level: c.risk_level,
  findings,
  legal_references: c.citations,
  model_name: settings.model_name,
  input_snapshot: { ...ctx.use_case, extracted_facts: ctx.facts },
  passage_ids: passageIds,
  classification: c,
  begruendung: answer.begruendung ?? [],
  zweifel: answer.zweifel ?? [],
  verworfene_passage_ids: cited.filter(id => !allowed.has(id)),
} }];
"""

JS_RESULT_PAGE = MCP_RESULT + r"""
const a = $('Antwort prüfen').first().json;
const c = a.classification;
let saved = null;
try { saved = mcpResult($input.first().json); } catch (e) { saved = { error: e.message }; }
const esc = s => String(s ?? '').replace(/[&<>"']/g, ch =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
const COLORS = { verboten: '#b42318', hoch: '#c4320a', begrenzt: '#b54708', minimal: '#027a48' };
const BG = { verboten: '#fef3f2', hoch: '#fff6ed', begrenzt: '#fffaeb', minimal: '#ecfdf3' };
const color = COLORS[c.risk_level] ?? '#344054';
const date = d => d ? d.split('-').reverse().join('.') : '';
const list = items => items.length ? '<ul>' + items.map(i => `<li>${i}</li>`).join('') + '</ul>' : '<p class="muted">–</p>';

const reasons = c.reasons.length
  ? list(c.reasons.map(r => `${esc(r.text)} <span class="cite">${esc(r.citation)}</span>`))
  : '<p>Keine Regel für verbotene Praktiken (Art. 5), Hochrisiko (Art. 6) oder Transparenzpflichten (Art. 50) trifft auf die angegebenen Fakten zu.</p>';
const why = list(a.begruendung.map(esc));
const rows = c.obligations.map(o => `<tr><td>${esc(o.obligation)}</td>
  <td><span class="cite">${esc(o.citation)}</span></td><td>${esc(o.addressee)}</td><td>${date(o.applies_from)}</td></tr>`).join('');
const duties = rows ? `<table><thead><tr><th>Pflicht</th><th>Fundstelle</th><th>Wer</th><th>ab</th></tr></thead><tbody>${rows}</tbody></table>` : '<p class="muted">–</p>';
const open = list(c.open_questions.map(q => esc(q.replace(/\s*\(Feld [a-z_0-9]+\)\.?/, ''))));
const notes = list([...c.notes, ...a.zweifel].map(esc));
const savedText = saved?.error ? `Nicht gespeichert: ${esc(saved.error)}`
  : `Gespeichert als Prüflauf ${esc(saved?.run_id ?? saved?.assessment_id ?? '')}, Status: zur menschlichen Prüfung.`;

const html = `<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KI-Vorprüfung: ${esc(c.risk_label)}</title>
<style>
 body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#101828;background:#f9fafb;margin:0;padding:24px;line-height:1.5}
 main{max-width:880px;margin:0 auto;background:#fff;border:1px solid #eaecf0;border-radius:12px;padding:28px}
 h1{font-size:20px;margin:0 0 4px} h2{font-size:16px;margin:28px 0 8px}
 .muted{color:#667085;font-size:14px}
 .badge{margin:20px 0;padding:18px 20px;border-radius:10px;border:2px solid ${color};background:${BG[c.risk_level] ?? '#f2f4f7'}}
 .badge .level{font-size:28px;font-weight:700;color:${color};text-transform:uppercase;letter-spacing:.04em}
 .badge .label{font-size:15px}
 .cite{white-space:normal;display:inline-block;font-size:13px;color:#344054;background:#f2f4f7;border-radius:4px;padding:1px 6px}
 table{width:100%;border-collapse:collapse;font-size:14px} th,td{text-align:left;padding:8px 6px;border-bottom:1px solid #eaecf0;vertical-align:top}
 th{color:#475467;font-weight:600} li{margin:4px 0}
 .warn{background:#fffaeb;border:1px solid #fedf89;border-radius:8px;padding:10px 12px;font-size:14px}
 footer{margin-top:28px;font-size:13px;color:#667085}
</style></head><body><main>
<h1>${esc(a.input_snapshot.name)}</h1>
<div class="muted">${esc(a.input_snapshot.company)} · ${esc(a.input_snapshot.department)}</div>
<div class="badge"><div class="level">${esc(c.risk_level)}</div><div class="label">${esc(c.risk_label)}</div></div>
${c.complete ? '' : '<p class="warn">Einige Fakten sind unklar. Das Ergebnis kann sich ändern, wenn die offenen Fragen unten beantwortet sind.</p>'}
<h2>Warum?</h2>${reasons}
<h2>Begründung mit Gesetzestext</h2>${why}
<h2>Pflichten-Checkliste</h2>${duties}
<h2>Offene Fragen</h2>${open}
<h2>Hinweise</h2>${notes}
<footer>${esc(c.disclaimer)} Rechtsstand: ${esc(c.rules_version)}.<br>${savedText}</footer>
</main></body></html>`;
return [{ json: { html } }];
"""


# KNOTEN ---------------------------------------------------------------------------------

def mcp_node(name, tool, json_input, x, y=0, on_error=None):
    node = {
        "parameters": {
            "endpointUrl": MCP,
            "tool": {"__rl": True, "mode": "id", "value": tool},
            "inputMode": "json",
            "jsonInput": json_input,
            "options": {"timeout": 120000},
        },
        "type": "@n8n/n8n-nodes-langchain.mcpClient",
        "typeVersion": 1.1,
        "position": [x, y],
        "id": nid(name),
        "name": name,
    }
    if on_error:
        node["onError"] = on_error
    return node


def code_node(name, js, x, y=0):
    return {"parameters": {"jsCode": js}, "type": "n8n-nodes-base.code",
            "typeVersion": 2, "position": [x, y], "id": nid(name),
            "name": name}


def llm_chain(name, system, text, x):
    return {
        "parameters": {
            "promptType": "define",
            "text": text,
            "messages": {"messageValues": [{"message": system}]},
            "batching": {},
        },
        "type": "@n8n/n8n-nodes-langchain.chainLlm",
        "typeVersion": 1.9,
        "position": [x, 0],
        "id": nid(name),
        "name": name,
    }


def llm_model(name, x):
    return {
        "parameters": {
            "model": {"__rl": True, "mode": "id", "value": MODEL},
            "responsesApiEnabled": False,
            "options": {"temperature": 0},
        },
        "type": "@n8n/n8n-nodes-langchain.lmChatOpenAi",
        "typeVersion": 1.3,
        "position": [x, 220],
        "id": nid(name),
        "name": name,
    }


def assign(name, value, kind="string"):
    return {"id": nid("assign/" + name), "name": name, "value": value,
            "type": kind}


def core_nodes(x0):
    """Ablauf ab dem geladenen/angelegten Use-Case (beide Workflows)."""

    step = 220
    x = lambda i: x0 + i * step  # noqa: E731
    return [
        code_node("Use-Case aufbereiten", JS_PREPARE, x(0)),
        llm_chain("Fakten extrahieren (LLM)", FACTS_SYSTEM,
                  "=Use-Case:\n{{ $json.use_case_text }}", x(1)),
        llm_model("LLM – Fakten", x(1)),
        code_node("Fakten prüfen", JS_CHECK_FACTS, x(2) + 100),
        mcp_node("Einstufen (Regel-Engine)", "classify_use_case",
                 "={{ { \"use_case_id\": $json.use_case.id, "
                 "\"facts\": $json.facts } }}", x(3) + 100),
        code_node("Ergebnis lesen", JS_READ_RESULT, x(4) + 100),
        mcp_node("Wortlaut laden (RAG)", "get_legal_passages",
                 "={{ { \"citations\": $json.classification.reason_citations, "
                 "\"max_passages_per_citation\": "
                 "$('Eingabe').first().json.max_absaetze_pro_zitat } }}",
                 x(5) + 100, on_error="continueRegularOutput"),
        code_node("Kontext bauen", JS_CONTEXT, x(6) + 100),
        llm_chain("Begründung schreiben (LLM)", REASON_SYSTEM,
                  "=Use-Case:\n{{ JSON.stringify($json.use_case, null, 2) }}"
                  "\n\nExtrahierte Fakten:\n"
                  "{{ JSON.stringify($json.facts, null, 2) }}\n\n"
                  "Ergebnis der Regel-Engine:\n{{ $json.classification_text }}"
                  "\n\nWortlaut (KI-Verordnung):\n{{ $json.context }}",
                  x(7) + 100),
        llm_model("LLM – Begründung", x(7) + 100),
        code_node("Antwort prüfen", JS_CHECK_ANSWER, x(8) + 200),
        mcp_node("Prüfung speichern", "save_assessment",
                 "={{ { use_case_id: $json.use_case_id, risk_level: "
                 "$json.risk_level, findings: $json.findings, "
                 "legal_references: $json.legal_references, model_name: "
                 "$json.model_name, input_snapshot: $json.input_snapshot, "
                 "passage_ids: $json.passage_ids, classification: "
                 "$json.classification } }}", x(9) + 200),
    ]


CORE_CHAIN = ["Use-Case aufbereiten", "Fakten extrahieren (LLM)",
              "Fakten prüfen", "Einstufen (Regel-Engine)", "Ergebnis lesen",
              "Wortlaut laden (RAG)", "Kontext bauen",
              "Begründung schreiben (LLM)", "Antwort prüfen",
              "Prüfung speichern"]


def connect(chain):
    connections = {
        a: {"main": [[{"node": b, "type": "main", "index": 0}]]}
        for a, b in zip(chain, chain[1:])
    }
    for model, chain_node in (("LLM – Fakten", "Fakten extrahieren (LLM)"),
                              ("LLM – Begründung",
                               "Begründung schreiben (LLM)")):
        connections[model] = {"ai_languageModel": [[
            {"node": chain_node, "type": "ai_languageModel", "index": 0}]]}
    return connections


def workflow(name, nodes, chain):
    return {"name": name, "nodes": nodes, "connections": connect(chain),
            "pinData": {}, "settings": {"executionOrder": "v1"},
            "active": False}


# WORKFLOW 1: MANUELL ----------------------------------------------------------------

def manual_workflow():
    nodes = [
        {"parameters": {}, "type": "n8n-nodes-base.manualTrigger",
         "typeVersion": 1, "position": [0, 0], "id": nid("Start"),
         "name": "Start"},
        {"parameters": {"assignments": {"assignments": [
            assign("use_case_id", "demo-mb-01"),
            assign("model_name", MODEL),
            assign("max_absaetze_pro_zitat", 3, "number")]}, "options": {}},
         "type": "n8n-nodes-base.set", "typeVersion": 3.4,
         "position": [220, 0], "id": nid("Eingabe"), "name": "Eingabe"},
        mcp_node("Use-Case laden", "get_use_case",
                 "={{ { \"use_case_id\": $json.use_case_id } }}", 440),
        *core_nodes(660),
    ]
    return workflow("Compliance Radar – Einstufung mit Regel-Engine v1", nodes,
                    ["Start", "Eingabe", "Use-Case laden", *CORE_CHAIN])


# WORKFLOW 2: WEB-FORMULAR -------------------------------------------------------------

ROLE_OPTIONS = [
    "Anbieter: Wir entwickeln das KI-System oder verkaufen es unter unserem Namen",
    "Betreiber: Wir nutzen ein zugekauftes KI-System",
    "Beides",
    "Weiß nicht",
]
YES_NO = ["Ja", "Nein", "Weiß nicht"]

FORM_FIELDS = [
    # (Label, Typ, Pflicht, Optionen/Platzhalter, Name in "Eingabe")
    ("Firma", "text", True, "z. B. Muster Maschinenbau GmbH", "firma"),
    ("Name des KI-Use-Cases", "text", True,
     "z. B. Optische Qualitätsprüfung per Kamera", "name"),
    ("Abteilung", "text", True, "z. B. Produktion", "abteilung"),
    ("Beschreibung", "textarea", True,
     "Was macht die KI? Welche Daten nutzt sie? Wer arbeitet damit, wer ist "
     "betroffen? Was passiert mit dem Ergebnis?", "beschreibung"),
    ("Unsere Rolle", "dropdown", True, ROLE_OPTIONS, "rolle"),
    ("Übernimmt die KI eine Sicherheitsfunktion in einer Maschine oder "
     "einem Produkt?", "dropdown", True, YES_NO, "sicherheitsfunktion"),
    ("Spricht das System direkt mit Menschen (z. B. Chatbot) oder erzeugt es "
     "Texte, Bilder oder Videos?", "dropdown", True, YES_NO,
     "interaktion_oder_generierung"),
    ("Wer ist betroffen? (z. B. Kunden, Beschäftigte, Bewerber)", "text",
     False, "z. B. Bediener an der Maschine", "betroffene_personen"),
]


def form_field(label, kind, required, extra):
    field = {"fieldLabel": label, "fieldType": kind, "requiredField": required}
    if kind == "dropdown":
        field["fieldOptions"] = {"values": [{"option": o} for o in extra]}
    else:
        field["placeholder"] = extra
    return field


def form_workflow():
    form_values = "$('Formular').first().json"
    assignments = [
        assign(key, f"={{{{ {form_values}[{json.dumps(label, ensure_ascii=False)}] ?? '' }}}}")
        for label, _, _, _, key in FORM_FIELDS
    ] + [assign("model_name", MODEL),
         assign("max_absaetze_pro_zitat", 3, "number")]

    intake_keys = ["rolle", "sicherheitsfunktion",
                   "interaktion_oder_generierung", "betroffene_personen"]
    intake = ", ".join(f"\"{k}\": $json.{k}" for k in intake_keys)

    nodes = [
        {
            "parameters": {
                "formTitle": "KI-Compliance-Radar: Vorprüfung nach dem EU AI Act",
                "formDescription": (
                    "Beschreibe deinen KI-Use-Case. Wir prüfen die "
                    "Risikoklasse nach der KI-Verordnung und zeigen die "
                    "Pflichten mit Artikeln und Fristen. Die Prüfung dauert "
                    "etwa eine Minute. Ergebnis ist eine Vorprüfung, keine "
                    "Rechtsberatung."),
                "formFields": {"values": [
                    form_field(label, kind, required, extra)
                    for label, kind, required, extra, _ in FORM_FIELDS]},
                "options": {"path": "ki-pruefung",
                            "buttonLabel": "Prüfen",
                            "appendAttribution": False},
            },
            "type": "n8n-nodes-base.formTrigger",
            "typeVersion": 2.3,
            "position": [0, 0],
            "id": nid("Formular"),
            "name": "Formular",
            "webhookId": nid("webhook/ki-pruefung"),
        },
        {"parameters": {"assignments": {"assignments": assignments},
                        "options": {}},
         "type": "n8n-nodes-base.set", "typeVersion": 3.4,
         "position": [220, 0], "id": nid("Eingabe/form"), "name": "Eingabe"},
        mcp_node("Use-Case anlegen", "create_use_case",
                 "={{ { \"name\": $json.name, \"company\": $json.firma, "
                 "\"department\": $json.abteilung, "
                 "\"description\": $json.beschreibung, "
                 f"\"intake_answers\": {{ {intake} }} }} }}}}", 440),
        *core_nodes(660),
        code_node("Ergebnisseite bauen", JS_RESULT_PAGE, 3100),
        {
            "parameters": {
                "operation": "completion",
                "respondWith": "showText",
                "responseText": "={{ $json.html }}",
            },
            "type": "n8n-nodes-base.form",
            "typeVersion": 2.3,
            "position": [3320, 0],
            "id": nid("Ergebnisseite"),
            "name": "Ergebnisseite",
            "webhookId": nid("webhook/ergebnisseite"),
        },
    ]
    # Speichern soll die Ergebnisseite nicht blockieren
    for node in nodes:
        if node["name"] == "Prüfung speichern":
            node["onError"] = "continueRegularOutput"
    return workflow("Compliance Radar – Web-Formular v1", nodes,
                    ["Formular", "Eingabe", "Use-Case anlegen", *CORE_CHAIN,
                     "Ergebnisseite bauen", "Ergebnisseite"])


def write(path: Path, data: dict):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
    print("geschrieben:", path.relative_to(HERE.parent))


if __name__ == "__main__":
    out = HERE / "workflows"
    write(out / "compliance-radar-classification-v1.json", manual_workflow())
    write(out / "compliance-radar-form-v1.json", form_workflow())
