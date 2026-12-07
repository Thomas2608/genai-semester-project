"""Fiktive Demo-Use-Cases aus dem Maschinenbau.

Quelle für db/seed-maschinenbau.sql (erzeugt mit
`python seed_demo_use_cases.py --sql`) und für den Speicher-Modus des
MCP-Servers. `facts` und `expected_risk_level` werden NICHT in die Datenbank
geschrieben: Im n8n-Workflow soll das LLM die Fakten selbst aus Beschreibung
und Intake-Antworten ableiten. Die Tests prüfen damit die Regel-Engine.
"""

COMPANY = "Muster Maschinenbau GmbH (fiktiv)"

# Keine der verbotenen Praktiken aus Art. 5 trifft auf die Demo-Fälle zu
_NOT_PROHIBITED = {
    "manipulative_techniques": False,
    "exploits_vulnerabilities": False,
    "intimate_imagery_without_consent": False,
    "child_sexual_abuse_material": False,
    "social_scoring": False,
    "crime_prediction_by_profiling": False,
    "untargeted_facial_scraping": False,
}

DEMO_USE_CASES = [
    {
        "id": "demo-mb-01",
        "name": "KI-Personenerkennung als Sicherheitsfunktion in Roboterzelle",
        "department": "Entwicklung Steuerungstechnik",
        "description": (
            "Unsere Montage-Roboterzelle erhält statt eines Schutzzauns eine "
            "Kamera mit neuronalem Netz. Es erkennt Personen im Arbeitsbereich "
            "und stoppt oder verlangsamt den Roboter (Sicherheitsfunktion). "
            "Das Modell wird mit Felddaten nachtrainiert. Wir verkaufen die "
            "Zelle unter unserem Namen mit CE-Kennzeichnung an Kunden in der EU."
        ),
        "intake_answers": {
            "company": COMPANY,
            "produkt": "Roboterzelle RZ-500 (Maschine)",
            "ki_funktion": "Personenerkennung per Kamera und neuronalem Netz",
            "sicherheitsfunktion": "Ja, ersetzt Schutzzaun/Lichtgitter, "
                                   "stoppt den Roboter bei Personen",
            "lernt_weiter": "Ja, Nachtraining mit Felddaten",
            "rolle": "Wir entwickeln die KI und bringen die Maschine unter "
                     "eigenem Namen in Verkehr",
            "betroffene_personen": "Bediener und Instandhalter beim Kunden",
            "biometrische_identifizierung": "Nein, nur Erkennung 'Mensch ja/nein'",
            "interaktion_mit_personen": "Nein",
        },
        "facts": {
            **_NOT_PROHIBITED,
            "is_ai_system": True,
            "role": "provider",
            "safety_component_or_product": True,
            "product_legislation": ["machinery"],
            "ml_safety_function": True,
            "annex_iii": [],
            "interacts_with_persons": False,
            "generates_synthetic_content": False,
            "emotion_recognition": False,
            "biometric_categorisation": False,
            "remote_biometric_identification": False,
        },
        "expected_risk_level": "hoch",
    },
    {
        "id": "demo-mb-02",
        "name": "Predictive Maintenance mit Service-Assistent",
        "department": "Kundendienst / Service",
        "description": (
            "Sensordaten (Vibration, Temperatur, Strom) unserer Werkzeug"
            "maschinen werden von einem ML-Modell ausgewertet, das Lagerschäden "
            "vorhersagt und Wartungstermine vorschlägt. Kunden-Techniker "
            "können zusätzlich einen Chat-Assistenten auf Basis eines "
            "Sprachmodells fragen, der Wartungsanleitungen und Fehlerursachen "
            "in Textform erklärt. Das System greift nicht in die Steuerung "
            "oder Sicherheitsfunktionen ein."
        ),
        "intake_answers": {
            "company": COMPANY,
            "produkt": "Cloud-Dienst 'MB Insight' zu unseren Werkzeugmaschinen",
            "ki_funktion": "Ausfallvorhersage per ML, Chat-Assistent (LLM)",
            "sicherheitsfunktion": "Nein, nur Wartungsplanung",
            "rolle": "Wir entwickeln und vertreiben den Dienst",
            "betroffene_personen": "Servicetechniker beim Kunden",
            "interaktion_mit_personen": "Ja, Chat-Assistent",
            "hinweis_auf_ki": "Bisher kein ausdrücklicher Hinweis",
            "personenbezogene_auswertung": "Nein, nur Maschinendaten",
        },
        "facts": {
            **_NOT_PROHIBITED,
            "is_ai_system": True,
            "role": "provider",
            "safety_component_or_product": False,
            "product_legislation": ["machinery"],
            "annex_iii": [],
            "interacts_with_persons": True,
            "ai_interaction_obvious": False,
            "generates_synthetic_content": True,
            "emotion_recognition": False,
            "biometric_categorisation": False,
            "remote_biometric_identification": False,
        },
        "expected_risk_level": "begrenzt",
    },
    {
        "id": "demo-mb-03",
        "name": "Optische Qualitätsprüfung von Frästeilen per Kamera",
        "department": "Produktion / Qualitätssicherung",
        "description": (
            "In unserer eigenen Fertigung prüft eine Kamera mit einem "
            "zugekauften Bildverarbeitungsmodell gefräste Bauteile auf "
            "Kratzer, Grate und Maßabweichungen und sortiert Ausschuss aus. "
            "Das System bewertet nur Bauteile, nicht die Mitarbeitenden, und "
            "hat keine Sicherheitsfunktion."
        ),
        "intake_answers": {
            "company": COMPANY,
            "produkt": "Interne Prüfstation in der Fertigung",
            "ki_funktion": "Bildklassifikation gut/schlecht",
            "sicherheitsfunktion": "Nein",
            "rolle": "Wir nutzen ein zugekauftes System (Anbieter: Lieferant)",
            "betroffene_personen": "Keine; Mitarbeitende werden nicht bewertet",
            "leistungsueberwachung_mitarbeitende": "Nein",
            "interaktion_mit_personen": "Nein, nur Anzeige gut/schlecht",
        },
        "facts": {
            **_NOT_PROHIBITED,
            "is_ai_system": True,
            "role": "deployer",
            "safety_component_or_product": False,
            "product_legislation": [],
            "annex_iii": [],
            "interacts_with_persons": False,
            "generates_synthetic_content": False,
            "emotion_recognition": False,
            "biometric_categorisation": False,
            "remote_biometric_identification": False,
            "used_at_workplace": True,
        },
        "expected_risk_level": "minimal",
    },
]


def as_use_case(demo: dict) -> dict:
    """Form wie list_use_cases/get_use_case (ohne Test-Felder)."""

    return {
        "id": demo["id"],
        "name": demo["name"],
        "company": demo["intake_answers"]["company"],
        "department": demo["department"],
        "description": demo["description"],
        "intake_answers": demo["intake_answers"],
    }
