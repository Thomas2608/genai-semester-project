"""Deterministische Risikoeinstufung nach der KI-Verordnung (EU) 2024/1689.

Das LLM extrahiert aus der Use-Case-Beschreibung nur Fakten (UseCaseFacts).
Die Einstufung selbst trifft diese Regel-Engine: gleiche Fakten ergeben immer
das gleiche Ergebnis, jede Aussage hat ein Artikelzitat.

Rechtsstand: KI-VO in der Fassung der VO (EU) 2026/1744 ("Digital Omnibus on
AI", in Kraft seit 27.07.2026). Wichtigste Änderungen gegenüber dem
Originaltext, den das RAG liefert:
  - Maschinenverordnung (EU) 2023/1230 steht jetzt in Anhang I Abschnitt B
    (vorher Abschnitt A). Für KI als Sicherheitsbauteil von Maschinen gelten
    die Anforderungen der KI-VO dann über das Maschinenrecht (Art. 2 Abs. 2).
  - Hochrisiko-Pflichten: Anhang III ab 02.12.2027, Anhang I ab 02.08.2028.
  - Neue Verbote Art. 5 Abs. 1 Buchst. ba/bb ab 02.12.2026.

Keine Rechtsberatung: Ergebnis ist eine Vorprüfung, die ein Mensch prüft.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


RULES_VERSION = "2026-12 (KI-VO i. d. F. VO (EU) 2026/1744)"

# RISIKOKLASSEN ---------------------------------------------------------------

RISK_LEVELS = ("verboten", "hoch", "begrenzt", "minimal")

RISK_LABELS = {
    "verboten": "Verbotene Praktik (Art. 5)",
    "hoch": "Hochrisiko-KI-System (Art. 6)",
    "begrenzt": "Begrenztes Risiko: Transparenzpflichten (Art. 50)",
    "minimal": "Minimales Risiko: keine besonderen Pflichten",
}

# Synonyme, die LLMs oder ältere Workflows gern liefern
_RISK_ALIASES = {
    "verboten": "verboten", "prohibited": "verboten",
    "unacceptable": "verboten", "unannehmbar": "verboten",
    "hoch": "hoch", "high": "hoch", "hochrisiko": "hoch",
    "high-risk": "hoch", "high_risk": "hoch",
    "begrenzt": "begrenzt", "limited": "begrenzt",
    "transparenzpflicht": "begrenzt", "transparency": "begrenzt",
    "minimal": "minimal", "gering": "minimal", "low": "minimal",
}


def normalize_risk_level(value: str) -> str:
    """'High' / 'hochrisiko' / ' hoch ' -> 'hoch'. Unbekannt -> ValueError."""

    key = (value or "").strip().lower()
    if key not in _RISK_ALIASES:
        raise ValueError(
            f"Ungültige Risikoklasse {value!r}. "
            f"Erlaubt: {', '.join(RISK_LEVELS)}"
        )
    return _RISK_ALIASES[key]


# GELTUNGSBEGINN ----------------------------------------------------------------

DATE_ART_5 = "2025-02-02"          # Art. 5 Abs. 1 Buchst. a-h, Art. 4
DATE_ART_5_NEW = "2026-12-02"      # Art. 5 Abs. 1 Buchst. ba, bb
DATE_ART_50 = "2026-08-02"
DATE_ANNEX_III = "2027-12-02"
DATE_ANNEX_I = "2028-08-02"


# ANHANG I: HARMONISIERUNGSRECHTSVORSCHRIFTEN -------------------------------------

ProductLegislation = Literal[
    "machinery", "toys", "recreational_craft", "lifts", "atex",
    "radio_equipment", "pressure_equipment", "cableways", "ppe",
    "gas_appliances", "medical_devices", "in_vitro_diagnostics",
    "civil_aviation_security", "two_three_wheel_vehicles",
    "agricultural_forestry_vehicles", "marine_equipment", "rail",
    "motor_vehicles", "civil_aviation",
]

ANNEX_I = {
    # Code: (Abschnitt, Bezeichnung)
    "machinery": ("B", "Maschinenverordnung (EU) 2023/1230 "
                       "(bis 19.01.2027 Maschinenrichtlinie 2006/42/EG)"),
    "toys": ("A", "Spielzeug-RL 2009/48/EG"),
    "recreational_craft": ("A", "Sportboote-RL 2013/53/EU"),
    "lifts": ("A", "Aufzüge-RL 2014/33/EU"),
    "atex": ("A", "ATEX-RL 2014/34/EU (explosionsgefährdete Bereiche)"),
    "radio_equipment": ("A", "Funkanlagen-RL 2014/53/EU"),
    "pressure_equipment": ("A", "Druckgeräte-RL 2014/68/EU"),
    "cableways": ("A", "Seilbahn-VO (EU) 2016/424"),
    "ppe": ("A", "PSA-VO (EU) 2016/425"),
    "gas_appliances": ("A", "Gasgeräte-VO (EU) 2016/426"),
    "medical_devices": ("A", "Medizinprodukte-VO (EU) 2017/745"),
    "in_vitro_diagnostics": ("A", "IVD-VO (EU) 2017/746"),
    "civil_aviation_security": ("B", "VO (EG) 300/2008 Luftsicherheit"),
    "two_three_wheel_vehicles": ("B", "VO (EU) 168/2013 (L-Fahrzeuge)"),
    "agricultural_forestry_vehicles": ("B", "VO (EU) 167/2013 "
                                            "(land- und forstw. Fahrzeuge)"),
    "marine_equipment": ("B", "Schiffsausrüstungs-RL 2014/90/EU"),
    "rail": ("B", "Eisenbahn-Interoperabilitäts-RL (EU) 2016/797"),
    "motor_vehicles": ("B", "VO (EU) 2018/858 und (EU) 2019/2144 "
                            "(Kraftfahrzeuge)"),
    "civil_aviation": ("B", "VO (EU) 2018/1139 (Zivilluftfahrt)"),
}


# ANHANG III: HOCHRISIKO-BEREICHE ---------------------------------------------------

AnnexIIIPoint = Literal[
    "1a", "1b", "1c", "2", "3a", "3b", "3c", "3d", "4a", "4b",
    "5a", "5b", "5c", "5d", "6a", "6b", "6c", "6d", "6e",
    "7a", "7b", "7c", "7d", "8a", "8b",
]

ANNEX_III = {
    "1a": "Biometrische Fernidentifizierung",
    "1b": "Biometrische Kategorisierung nach sensiblen Merkmalen",
    "1c": "Emotionserkennung",
    "2": "Sicherheitsbauteil kritischer Infrastruktur (digitale Infrastruktur, "
         "Straßenverkehr, Wasser, Gas, Wärme, Strom)",
    "3a": "Bildung: Zugang/Zulassung",
    "3b": "Bildung: Bewertung von Lernergebnissen",
    "3c": "Bildung: Bewertung des angemessenen Bildungsniveaus",
    "3d": "Bildung: Überwachung bei Prüfungen",
    "4a": "Beschäftigung: Einstellung/Auswahl (Stellenanzeigen, "
          "Bewerbungen sichten/filtern, Bewerber bewerten)",
    "4b": "Beschäftigung: Entscheidungen über Arbeitsverhältnis, Beförderung, "
          "Kündigung, Aufgabenzuweisung nach Verhalten/Merkmalen, "
          "Überwachung und Bewertung von Leistung und Verhalten",
    "5a": "Anspruch auf öffentliche Unterstützungsleistungen",
    "5b": "Kreditwürdigkeit/Bonität natürlicher Personen",
    "5c": "Risikobewertung und Preisbildung Lebens-/Krankenversicherung",
    "5d": "Notrufe bewerten, Einsätze priorisieren, Triage",
    "6a": "Strafverfolgung: Risiko, Opfer zu werden",
    "6b": "Strafverfolgung: Lügendetektoren u. ä.",
    "6c": "Strafverfolgung: Verlässlichkeit von Beweismitteln",
    "6d": "Strafverfolgung: Risiko einer (erneuten) Straffälligkeit",
    "6e": "Strafverfolgung: Profiling",
    "7a": "Migration: Lügendetektoren u. ä.",
    "7b": "Migration: Risikobewertung von Personen",
    "7c": "Migration: Prüfung von Asyl-, Visums-, Aufenthaltsanträgen",
    "7d": "Migration: Erkennung/Identifizierung von Personen",
    "8a": "Justiz: Unterstützung bei Rechtsauslegung/-anwendung",
    "8b": "Demokratische Prozesse: Beeinflussung von Wahlen",
}

Art63Exception = Literal[
    "narrow_procedural_task",
    "improves_human_result",
    "detects_patterns_without_replacing",
    "preparatory_task",
]

_ART_6_3 = {
    "narrow_procedural_task": ("a", "eng gefasste Verfahrensaufgabe"),
    "improves_human_result": ("b", "verbessert das Ergebnis einer zuvor "
                                   "abgeschlossenen menschlichen Tätigkeit"),
    "detects_patterns_without_replacing": ("c", "erkennt Entscheidungsmuster, "
                                                "ohne die menschliche "
                                                "Bewertung zu ersetzen"),
    "preparatory_task": ("d", "vorbereitende Aufgabe für eine Bewertung"),
}


# EINGABE: FAKTEN ---------------------------------------------------------------------

def _f(description: str):
    return Field(default=None, description=description)


class UseCaseFacts(BaseModel):
    """Strukturierte Fakten zu einem KI-Use-Case.

    null = unbekannt. Unbekannte Fakten werden als offene Frage gemeldet.
    """

    model_config = ConfigDict(extra="forbid")

    # Anwendungsbereich
    is_ai_system: bool | None = _f(
        "KI-System nach Art. 3 Nr. 1: maschinengestützt, mit gewisser "
        "Autonomie, leitet aus Eingaben Vorhersagen, Inhalte, Empfehlungen "
        "oder Entscheidungen ab (z. B. ML-Modell). Reine Wenn-dann-Regeln "
        "oder klassische Statistik: false.")
    role: Literal["provider", "deployer", "both"] | None = _f(
        "provider = Anbieter (entwickelt das System oder bringt es unter "
        "eigenem Namen in Verkehr, z. B. Maschinenbauer mit KI in eigener "
        "Maschine); deployer = Betreiber (nutzt ein fremdes System in "
        "eigener Verantwortung); both = beides.")
    military_or_defence_only: bool | None = _f(
        "Ausschließlich für militärische, Verteidigungs- oder nationale "
        "Sicherheitszwecke (Art. 2 Abs. 3).")
    research_only: bool | None = _f(
        "Ausschließlich wissenschaftliche Forschung/Entwicklung, noch nicht "
        "in Verkehr gebracht oder in Betrieb genommen (Art. 2 Abs. 6, 8).")

    # Art. 5 verbotene Praktiken
    manipulative_techniques: bool | None = _f(
        "Unterschwellige, manipulative oder täuschende Techniken, die das "
        "Verhalten wesentlich verzerren und erheblichen Schaden verursachen "
        "können (Art. 5 Abs. 1 Buchst. a).")
    exploits_vulnerabilities: bool | None = _f(
        "Nutzt Schwächen wegen Alter, Behinderung oder sozialer/"
        "wirtschaftlicher Lage aus, mit erheblichem Schaden (Buchst. b).")
    intimate_imagery_without_consent: bool | None = _f(
        "Erzeugt/manipuliert realistische intime oder sexuell explizite "
        "Darstellungen identifizierbarer Personen ohne deren Einwilligung "
        "(Buchst. ba).")
    child_sexual_abuse_material: bool | None = _f(
        "Erzeugt/manipuliert Darstellungen sexuellen Kindesmissbrauchs "
        "(Buchst. bb).")
    social_scoring: bool | None = _f(
        "Bewertet Personen nach Sozialverhalten/Persönlichkeit mit "
        "nachteiliger Behandlung in anderen Zusammenhängen (Buchst. c).")
    crime_prediction_by_profiling: bool | None = _f(
        "Sagt Straftaten einzelner Personen allein aufgrund von Profiling "
        "oder Persönlichkeitsmerkmalen vorher (Buchst. d).")
    untargeted_facial_scraping: bool | None = _f(
        "Ungezieltes Auslesen von Gesichtsbildern aus Internet/Videoüber"
        "wachung für Gesichtserkennungsdatenbanken (Buchst. e).")
    emotion_recognition: bool | None = _f(
        "Erkennt oder leitet Emotionen/Absichten natürlicher Personen aus "
        "biometrischen Daten ab (Mimik, Stimme, Gestik). Müdigkeit oder "
        "Schmerz allein sind keine Emotionen.")
    emotion_recognition_setting: Literal[
        "workplace", "education", "other"] | None = _f(
        "Wo die Emotionserkennung eingesetzt wird: Arbeitsplatz, "
        "Bildungseinrichtung oder anderswo (Buchst. f).")
    emotion_recognition_medical_or_safety: bool | None = _f(
        "Emotionserkennung dient ausschließlich medizinischen oder "
        "Sicherheitsgründen (Ausnahme in Buchst. f).")
    biometric_categorisation: bool | None = _f(
        "Ordnet Personen anhand biometrischer Daten Kategorien zu.")
    biometric_categorisation_sensitive_traits: bool | None = _f(
        "Die biometrische Kategorisierung leitet Rasse, politische Meinung, "
        "Gewerkschaftszugehörigkeit, religiöse/weltanschauliche "
        "Überzeugung, Sexualleben oder sexuelle Orientierung ab "
        "(Buchst. g).")
    remote_biometric_identification: bool | None = _f(
        "Identifiziert Personen aus der Ferne biometrisch (Abgleich mit "
        "Datenbank). Reine Verifizierung (Ausweis/Zutritt 1:1) zählt nicht.")
    realtime_rbi_public_law_enforcement: bool | None = _f(
        "Biometrische Echtzeit-Fernidentifizierung in öffentlich "
        "zugänglichen Räumen zur Strafverfolgung (Buchst. h).")

    # Art. 6 Abs. 1 + Anhang I
    safety_component_or_product: bool | None = _f(
        "Die KI ist Sicherheitsbauteil eines Produkts (erfüllt eine "
        "Sicherheitsfunktion oder ihr Ausfall gefährdet Gesundheit/"
        "Sicherheit, Art. 3 Nr. 14) oder selbst ein solches Produkt. "
        "KI nur für Qualität, Wartungsplanung oder Effizienz: false.")
    product_legislation: list[ProductLegislation] | None = _f(
        "Produktrecht nach Anhang I, unter das das Produkt fällt, z. B. "
        "['machinery'] für Maschinen.")
    third_party_conformity_assessment: bool | None = _f(
        "Das Produktrecht verlangt für das Produkt eine "
        "Konformitätsbewertung durch Dritte (notifizierte Stelle).")
    ml_safety_function: bool | None = _f(
        "Sicherheitsbauteil/eingebettetes System mit ganz oder teilweise "
        "selbstentwickelndem Verhalten (maschinelles Lernen), das "
        "Sicherheitsfunktionen gewährleistet (Maschinenverordnung "
        "Anhang I Teil A Nr. 5/6).")

    # Art. 6 Abs. 2/3 + Anhang III
    annex_iii: list[AnnexIIIPoint] | None = _f(
        "Zutreffende Punkte aus Anhang III, z. B. '4a' (Recruiting), '4b' "
        "(Leistungs-/Verhaltensüberwachung von Beschäftigten, Entscheidungen "
        "im Arbeitsverhältnis), '2' (Sicherheitsbauteil kritischer "
        "Infrastruktur), '5b' (Bonität). Leere Liste = keiner.")
    art_6_3_exception: Art63Exception | None = _f(
        "Nur bei Anhang III: Ausnahme nach Art. 6 Abs. 3, wenn kein "
        "erhebliches Risiko besteht: narrow_procedural_task, "
        "improves_human_result, detects_patterns_without_replacing, "
        "preparatory_task. null = keine Ausnahme.")
    profiling_of_persons: bool | None = _f(
        "Das System erstellt Profile natürlicher Personen (Art. 4 Nr. 4 "
        "DSGVO), z. B. Bewertung von Leistung, Verhalten, Zuverlässigkeit.")

    # Art. 50 Transparenz
    interacts_with_persons: bool | None = _f(
        "Interagiert direkt mit natürlichen Personen (z. B. Chatbot, "
        "Sprachassistent).")
    ai_interaction_obvious: bool | None = _f(
        "Für eine verständige Person ist offensichtlich, dass sie mit "
        "einer KI interagiert.")
    generates_synthetic_content: bool | None = _f(
        "Erzeugt synthetische Audio-, Bild-, Video- oder Textinhalte "
        "(generative KI).")
    deepfake: bool | None = _f(
        "Erzeugt/manipuliert Bild-, Ton- oder Videoinhalte, die echten "
        "Personen, Orten oder Ereignissen ähneln und echt wirken.")
    public_interest_text: bool | None = _f(
        "Erzeugt Texte, die veröffentlicht werden, um die Öffentlichkeit "
        "über Angelegenheiten von öffentlichem Interesse zu informieren.")
    editorial_responsibility: bool | None = _f(
        "Solche Texte werden von Menschen geprüft und eine Person/Stelle "
        "trägt die redaktionelle Verantwortung.")

    # Betreiberpflichten
    used_at_workplace: bool | None = _f(
        "Das System wird am Arbeitsplatz eingesetzt bzw. betrifft "
        "Beschäftigte.")
    public_body_or_public_service: bool | None = _f(
        "Betreiber ist öffentliche Stelle oder private Stelle, die "
        "öffentliche Dienste erbringt (Art. 27).")


FACT_FIELDS = tuple(UseCaseFacts.model_fields)


# ERGEBNIS ----------------------------------------------------------------------------

class _Result:

    def __init__(self):
        self.reasons: list[dict] = []
        self.obligations: list[dict] = []
        self.open_questions: list[str] = []
        self.notes: list[str] = []

    def reason(self, rule: str, citation: str, text: str):
        self.reasons.append(
            {"rule": rule, "citation": citation, "text": text})

    def duty(self, obligation: str, citation: str, addressee: str,
             applies_from: str | None, source: str = "KI-VO"):
        self.obligations.append({
            "obligation": obligation,
            "citation": citation,
            "addressee": addressee,
            "applies_from": applies_from,
            "source": source,
        })

    def ask(self, question: str):
        if question not in self.open_questions:
            self.open_questions.append(question)

    def build(self, risk_level: str, in_scope: bool = True) -> dict:
        citations = []
        for item in self.reasons + self.obligations:
            if item.get("source", "KI-VO") != "KI-VO":
                continue
            if item["citation"] not in citations:
                citations.append(item["citation"])
        reason_citations = list(dict.fromkeys(
            r["citation"] for r in self.reasons))
        return {
            "risk_level": risk_level,
            "risk_label": RISK_LABELS[risk_level],
            "in_scope": in_scope,
            "complete": not self.open_questions,
            "reasons": self.reasons,
            "obligations": self.obligations,
            "reason_citations": reason_citations,
            "citations": citations,
            "open_questions": self.open_questions,
            "notes": self.notes,
            "rules_version": RULES_VERSION,
            "disclaimer": "Regelbasierte Vorprüfung, keine Rechtsberatung. "
                          "Menschliche Prüfung erforderlich.",
        }


# REGELN ------------------------------------------------------------------------------

# (Feld, Buchstabe, Beschreibung, Geltungsbeginn)
_PROHIBITIONS = (
    ("manipulative_techniques", "a",
     "Manipulative oder täuschende Techniken mit erheblichem Schaden",
     DATE_ART_5),
    ("exploits_vulnerabilities", "b",
     "Ausnutzung der Schutzbedürftigkeit von Personen", DATE_ART_5),
    ("intimate_imagery_without_consent", "ba",
     "Intime Darstellungen identifizierbarer Personen ohne Einwilligung",
     DATE_ART_5_NEW),
    ("child_sexual_abuse_material", "bb",
     "Darstellungen sexuellen Kindesmissbrauchs", DATE_ART_5_NEW),
    ("social_scoring", "c", "Social Scoring", DATE_ART_5),
    ("crime_prediction_by_profiling", "d",
     "Vorhersage von Straftaten allein durch Profiling", DATE_ART_5),
    ("untargeted_facial_scraping", "e",
     "Ungezieltes Auslesen von Gesichtsbildern", DATE_ART_5),
)


def _check_prohibitions(f: UseCaseFacts, r: _Result) -> list[str]:
    hits = []

    for field, letter, label, date in _PROHIBITIONS:
        value = getattr(f, field)
        if value:
            hits.append(date)
            r.reason("Verbotene Praktik",
                     f"Art. 5 Abs. 1 Buchst. {letter}",
                     f"{label}.")
        elif value is None:
            r.ask(f"Art. 5 Abs. 1 Buchst. {letter}: {label}? "
                  f"(Feld {field})")

    if f.emotion_recognition:
        setting = f.emotion_recognition_setting
        if setting in ("workplace", "education"):
            where = "am Arbeitsplatz" if setting == "workplace" \
                else "in Bildungseinrichtungen"
            if f.emotion_recognition_medical_or_safety:
                r.notes.append(
                    f"Emotionserkennung {where} ist nur erlaubt, weil sie "
                    "ausschließlich medizinischen oder Sicherheitsgründen "
                    "dient (Art. 5 Abs. 1 Buchst. f). Diesen Zweck "
                    "dokumentieren.")
            elif f.emotion_recognition_medical_or_safety is None:
                r.ask("Dient die Emotionserkennung ausschließlich "
                      "medizinischen oder Sicherheitsgründen? Sonst "
                      "verboten (Art. 5 Abs. 1 Buchst. f). "
                      "(Feld emotion_recognition_medical_or_safety)")
            else:
                hits.append(DATE_ART_5)
                r.reason("Verbotene Praktik", "Art. 5 Abs. 1 Buchst. f",
                         f"Emotionserkennung {where}.")
        elif setting is None:
            r.ask("Wird die Emotionserkennung am Arbeitsplatz oder in "
                  "Bildungseinrichtungen eingesetzt? "
                  "(Feld emotion_recognition_setting)")

    if f.biometric_categorisation and \
            f.biometric_categorisation_sensitive_traits:
        hits.append(DATE_ART_5)
        r.reason("Verbotene Praktik", "Art. 5 Abs. 1 Buchst. g",
                 "Biometrische Kategorisierung, die Rasse, politische "
                 "Meinung, Religion, Sexualleben o. ä. ableitet.")
    elif f.biometric_categorisation and \
            f.biometric_categorisation_sensitive_traits is None:
        r.ask("Leitet die biometrische Kategorisierung Rasse, politische "
              "Meinung, Gewerkschaftszugehörigkeit, Religion oder sexuelle "
              "Orientierung ab? (Feld "
              "biometric_categorisation_sensitive_traits)")

    if f.realtime_rbi_public_law_enforcement:
        hits.append(DATE_ART_5)
        r.reason("Verbotene Praktik", "Art. 5 Abs. 1 Buchst. h",
                 "Biometrische Echtzeit-Fernidentifizierung in öffentlich "
                 "zugänglichen Räumen zur Strafverfolgung.")
        r.notes.append("Eng begrenzte Ausnahmen (gezielte Opfersuche, "
                       "Terrorgefahr, schwere Straftaten) nur mit "
                       "Genehmigung nach Art. 5 Abs. 2 bis 7.")

    return hits


def _check_annex_i(f: UseCaseFacts, r: _Result) -> list[str]:
    """Art. 6 Abs. 1. Gibt die betroffenen Abschnitte ('A'/'B') zurück."""

    sections = []
    laws = f.product_legislation or []

    if f.safety_component_or_product is None:
        if laws:
            r.ask("Ist die KI ein Sicherheitsbauteil des Produkts (erfüllt "
                  "sie eine Sicherheitsfunktion oder gefährdet ihr Ausfall "
                  "Personen)? (Feld safety_component_or_product)")
        return sections

    if not f.safety_component_or_product:
        if laws:
            r.notes.append(
                "Produkt fällt unter Anhang I, die KI ist aber kein "
                "Sicherheitsbauteil (Art. 3 Nr. 14, Art. 6 Abs. 1). "
                "Kein Hochrisiko nach Art. 6 Abs. 1.")
        return sections

    if not laws:
        r.ask("Unter welches Produktrecht aus Anhang I fällt das Produkt "
              "(z. B. Maschinenverordnung)? (Feld product_legislation)")
        return sections

    for code in laws:
        section, name = ANNEX_I[code]
        third = f.third_party_conformity_assessment

        if code == "machinery" and f.ml_safety_function and third is None:
            third = True
            r.notes.append(
                "Sicherheitsfunktion mit maschinellem Lernen: Die "
                "Maschinenverordnung (EU) 2023/1230 führt solche "
                "Sicherheitsbauteile/Maschinen in Anhang I Teil A Nr. 5/6; "
                "dafür ist eine notifizierte Stelle vorgeschrieben "
                "(Art. 25 Abs. 2 MVO). Daher Konformitätsbewertung durch "
                "Dritte angenommen.")

        if third:
            sections.append(section)
            r.reason("Hochrisiko über Produktrecht",
                     "Art. 6 Abs. 1",
                     f"Sicherheitsbauteil eines Produkts nach {name} "
                     f"(Anhang I Abschnitt {section}), das einer "
                     "Konformitätsbewertung durch Dritte unterliegt.")
            r.reason("Hochrisiko über Produktrecht",
                     f"Anhang I Abschnitt {section}",
                     f"{name} ist in Anhang I Abschnitt {section} "
                     "aufgeführt.")
        elif third is None:
            r.ask(f"Verlangt {name} für dieses Produkt eine "
                  "Konformitätsbewertung durch eine notifizierte Stelle? "
                  "(Feld third_party_conformity_assessment)")
        else:
            r.notes.append(
                f"Kein Hochrisiko nach Art. 6 Abs. 1: {name} verlangt "
                "keine Konformitätsbewertung durch Dritte (Art. 6 Abs. 1 "
                "Buchst. b).")

    return list(dict.fromkeys(sections))


def _check_annex_iii(f: UseCaseFacts, r: _Result) -> list[str]:
    """Art. 6 Abs. 2/3. Gibt die Hochrisiko-Punkte aus Anhang III zurück."""

    points = list(f.annex_iii or [])
    if f.remote_biometric_identification:
        points.append("1a")
    if f.biometric_categorisation:
        points.append("1b")
    if f.emotion_recognition:
        points.append("1c")
    points = [p for p in dict.fromkeys(points)]

    if f.annex_iii is None and not points:
        r.ask("Fällt der Einsatzzweck unter einen Bereich aus Anhang III "
              "(z. B. Personalauswahl, Leistungsüberwachung von "
              "Beschäftigten, kritische Infrastruktur)? (Feld annex_iii)")
        return []

    if not points:
        return []

    exception = f.art_6_3_exception
    if exception and f.profiling_of_persons is None:
        r.ask("Erstellt das System Profile natürlicher Personen? Dann "
              "greift die Ausnahme nach Art. 6 Abs. 3 nie. "
              "(Feld profiling_of_persons)")

    if exception and f.profiling_of_persons is False:
        letter, label = _ART_6_3[exception]
        for p in points:
            r.notes.append(
                f"Anhang III Nr. {_cite_point(p)} ({ANNEX_III[p]}) "
                f"zutreffend, aber Ausnahme Art. 6 Abs. 3 Buchst. {letter}: "
                f"{label}.")
        r.reason("Ausnahme vom Hochrisiko",
                 f"Art. 6 Abs. 3 UAbs. 2 Buchst. {letter}",
                 f"Kein erhebliches Risiko: {label}.")
        r.duty("Bewertung, warum das System nicht hochriskant ist, vor dem "
               "Inverkehrbringen dokumentieren und Behörden auf Verlangen "
               "vorlegen", "Art. 6 Abs. 4", "Anbieter", DATE_ANNEX_III)
        r.duty("System trotz Ausnahme in der EU-Datenbank registrieren",
               "Art. 49 Abs. 2", "Anbieter", DATE_ANNEX_III)
        return []

    for p in points:
        r.reason("Hochrisiko nach Anhang III", f"Anhang III Nr. "
                 f"{_cite_point(p)}", ANNEX_III[p] + ".")
    r.reason("Hochrisiko nach Anhang III", "Art. 6 Abs. 2",
             "In Anhang III genannte KI-Systeme gelten als hochriskant.")
    if exception and f.profiling_of_persons:
        r.reason("Keine Ausnahme wegen Profiling",
                 "Art. 6 Abs. 3 UAbs. 3",
                 "Systeme, die Profiling natürlicher Personen vornehmen, "
                 "gelten immer als hochriskant.")
    return points


def _cite_point(point: str) -> str:
    """'4a' -> '4 Buchst. a', '2' -> '2'."""

    if point[-1].isalpha():
        return f"{point[:-1]} Buchst. {point[-1]}"
    return point


def _check_transparency(f: UseCaseFacts, r: _Result) -> bool:
    found = False

    if f.interacts_with_persons:
        if f.ai_interaction_obvious:
            r.notes.append("Direkte Interaktion mit Personen, KI aber "
                           "offensichtlich: kein Hinweis nötig "
                           "(Art. 50 Abs. 1).")
        else:
            found = True
            r.reason("Transparenzpflicht", "Art. 50 Abs. 1",
                     "System interagiert direkt mit natürlichen Personen.")
            r.duty("Personen informieren, dass sie mit einer KI "
                   "interagieren (spätestens bei der ersten Interaktion)",
                   "Art. 50 Abs. 1", "Anbieter", DATE_ART_50)
            if f.ai_interaction_obvious is None:
                r.ask("Ist für Nutzer offensichtlich, dass sie mit einer KI "
                      "sprechen? (Feld ai_interaction_obvious)")
    elif f.interacts_with_persons is None:
        r.ask("Interagiert das System direkt mit Menschen (z. B. Chatbot)? "
              "(Feld interacts_with_persons)")

    if f.generates_synthetic_content:
        found = True
        r.reason("Transparenzpflicht", "Art. 50 Abs. 2",
                 "System erzeugt synthetische Inhalte.")
        r.duty("Erzeugte Inhalte maschinenlesbar als KI-generiert "
               "kennzeichnen (z. B. Wasserzeichen, Metadaten)",
               "Art. 50 Abs. 2", "Anbieter", DATE_ART_50)
        r.notes.append("Für generative Systeme, die vor dem 02.08.2026 in "
                       "Verkehr gebracht wurden, gilt Art. 50 Abs. 2 ab "
                       "02.12.2026 (Übergangsfrist VO (EU) 2026/1744).")
    elif f.generates_synthetic_content is None:
        r.ask("Erzeugt das System Texte, Bilder, Audio oder Video? "
              "(Feld generates_synthetic_content)")

    if f.emotion_recognition or f.biometric_categorisation:
        found = True
        r.reason("Transparenzpflicht", "Art. 50 Abs. 3",
                 "Emotionserkennung oder biometrische Kategorisierung.")
        r.duty("Betroffene Personen über den Betrieb des Systems "
               "informieren; DSGVO beachten", "Art. 50 Abs. 3",
               "Betreiber", DATE_ART_50)

    if f.deepfake:
        found = True
        r.reason("Transparenzpflicht", "Art. 50 Abs. 4",
                 "System erzeugt Deepfakes.")
        r.duty("Offenlegen, dass Inhalte künstlich erzeugt oder "
               "manipuliert wurden", "Art. 50 Abs. 4", "Betreiber",
               DATE_ART_50)

    if f.public_interest_text and not f.editorial_responsibility:
        found = True
        r.reason("Transparenzpflicht", "Art. 50 Abs. 4 UAbs. 2",
                 "KI-Texte zu Angelegenheiten von öffentlichem Interesse "
                 "ohne redaktionelle Verantwortung.")
        r.duty("Offenlegen, dass der Text KI-generiert ist",
               "Art. 50 Abs. 4 UAbs. 2", "Betreiber", DATE_ART_50)

    return found


def _high_risk_duties(f: UseCaseFacts, r: _Result,
                      sections: list[str], annex_iii: list[str]):
    provider = f.role in ("provider", "both", None)
    deployer = f.role in ("deployer", "both", None)
    full_regime = bool(annex_iii) or "A" in sections
    date = DATE_ANNEX_III if annex_iii else DATE_ANNEX_I

    if "B" in sections:
        r.notes.append(
            "Anhang I Abschnitt B (u. a. Maschinenverordnung seit VO (EU) "
            "2026/1744): Von der KI-VO gelten nur Art. 6 Abs. 1, Art. 60a "
            "und Art. 102 bis 112 (Art. 2 Abs. 2). Die KI-Anforderungen "
            "werden über delegierte Rechtsakte zum Produktrecht "
            "eingeführt (bis 02.08.2028).")
        r.duty("Hochrisiko-Einstufung über das Produktrecht umsetzen; "
               "KI-Anforderungen gelten über das Produktrecht",
               "Art. 2 Abs. 2", "Anbieter", DATE_ANNEX_I)
        if "machinery" in (f.product_legislation or []):
            r.duty("Konformitätsbewertung mit notifizierter Stelle "
                   "(EU-Baumusterprüfung, umfassende QS oder "
                   "Einzelprüfung)", "MVO Art. 25 Abs. 2, Anhang I Teil A "
                   "Nr. 5/6", "Hersteller", "2027-01-20", source="MVO")
            r.duty("Grundlegende Sicherheits- und Gesundheitsschutz"
                   "anforderungen erfüllen, insb. Steuerungen mit "
                   "selbstentwickelndem Verhalten, Schutz gegen "
                   "Manipulation", "MVO Anhang III Nr. 1.1.9, 1.2.1",
                   "Hersteller", "2027-01-20", source="MVO")
            r.duty("Delegierte Rechtsakte der Kommission mit "
                   "KI-Anforderungen für Maschinen verfolgen",
                   "Art. 2 Abs. 2", "Hersteller", DATE_ANNEX_I)

    if full_regime and provider:
        for text, cite in (
            ("Risikomanagementsystem über den ganzen Lebenszyklus",
             "Art. 9"),
            ("Daten-Governance: Trainings-, Validierungs- und Testdaten "
             "relevant, repräsentativ, möglichst fehlerfrei", "Art. 10"),
            ("Technische Dokumentation nach Anhang IV (KMU/SMC: "
             "vereinfachtes Formular)", "Art. 11"),
            ("Automatische Protokollierung (Logs)", "Art. 12"),
            ("Transparenz und Betriebsanleitung für Betreiber", "Art. 13"),
            ("Menschliche Aufsicht ermöglichen", "Art. 14"),
            ("Genauigkeit, Robustheit und Cybersicherheit", "Art. 15"),
            ("Qualitätsmanagementsystem", "Art. 17"),
            ("Dokumentation 10 Jahre aufbewahren", "Art. 18"),
            ("Automatisch erzeugte Protokolle aufbewahren", "Art. 19"),
            ("Korrekturmaßnahmen und Informationspflicht bei "
             "Nichtkonformität", "Art. 20"),
            ("EU-Konformitätserklärung", "Art. 47"),
            ("CE-Kennzeichnung", "Art. 48"),
            ("Beobachtung nach dem Inverkehrbringen", "Art. 72"),
            ("Schwerwiegende Vorfälle melden", "Art. 73"),
        ):
            r.duty(text, cite, "Anbieter", date)

        if annex_iii:
            r.duty("Konformitätsbewertung (Anhang III Nr. 2-8: in der "
                   "Regel interne Kontrolle nach Anhang VI)",
                   "Art. 43 Abs. 2", "Anbieter", DATE_ANNEX_III)
            r.duty("Registrierung in der EU-Datenbank", "Art. 49 Abs. 1",
                   "Anbieter", DATE_ANNEX_III)
        if "A" in sections:
            r.duty("Konformitätsbewertung im Verfahren des Produktrechts, "
                   "einschließlich der Anforderungen der KI-VO",
                   "Art. 43 Abs. 3", "Anbieter", DATE_ANNEX_I)
            r.duty("Produkthersteller gilt als Anbieter, wenn das System "
                   "mit dem Produkt unter seinem Namen in Verkehr kommt",
                   "Art. 25 Abs. 3", "Hersteller", DATE_ANNEX_I)

    if full_regime and deployer:
        for text, cite in (
            ("System gemäß Betriebsanleitung verwenden", "Art. 26 Abs. 1"),
            ("Menschliche Aufsicht durch kompetente, befugte Personen",
             "Art. 26 Abs. 2"),
            ("Eingabedaten relevant und repräsentativ halten",
             "Art. 26 Abs. 4"),
            ("Betrieb überwachen, Risiken und Vorfälle dem Anbieter melden",
             "Art. 26 Abs. 5"),
            ("Protokolle mindestens 6 Monate aufbewahren",
             "Art. 26 Abs. 6"),
        ):
            r.duty(text, cite, "Betreiber", date)

        if f.used_at_workplace:
            r.duty("Arbeitnehmervertreter und betroffene Beschäftigte vor "
                   "Inbetriebnahme informieren (in DE zusätzlich "
                   "Mitbestimmung § 87 Abs. 1 Nr. 6 BetrVG prüfen)",
                   "Art. 26 Abs. 7", "Betreiber", date)
        elif f.used_at_workplace is None:
            r.ask("Wird das System am Arbeitsplatz eingesetzt? "
                  "(Feld used_at_workplace)")

        if annex_iii:
            r.duty("Betroffene Personen informieren, dass über sie mit "
                   "Hilfe eines Hochrisiko-KI-Systems entschieden wird",
                   "Art. 26 Abs. 11", "Betreiber", DATE_ANNEX_III)
            r.duty("Recht auf Erläuterung der Entscheidung bedienen",
                   "Art. 86", "Betreiber", DATE_ANNEX_III)
            if f.public_body_or_public_service or \
                    {"5b", "5c"} & set(annex_iii):
                r.duty("Grundrechte-Folgenabschätzung vor dem Einsatz",
                       "Art. 27", "Betreiber", DATE_ANNEX_III)

        r.notes.append("Betreiber wird selbst Anbieter, wenn er das System "
                       "unter eigenem Namen anbietet, wesentlich verändert "
                       "oder die Zweckbestimmung ändert (Art. 25 Abs. 1).")


def classify(facts: UseCaseFacts | dict) -> dict:
    """Risikoklasse + Pflichten-Checkliste mit Artikelzitaten."""

    f = facts if isinstance(facts, UseCaseFacts) \
        else UseCaseFacts.model_validate(facts)
    r = _Result()

    # Anwendungsbereich
    if f.is_ai_system is False:
        r.reason("Kein KI-System", "Art. 3 Nr. 1",
                 "Das System erfüllt die Definition eines KI-Systems nicht; "
                 "die KI-VO ist nicht anwendbar.")
        return r.build("minimal", in_scope=False)
    if f.is_ai_system is None:
        r.ask("Ist es ein KI-System im Sinne von Art. 3 Nr. 1 (lernt/"
              "inferiert aus Daten), oder nur feste Regeln? "
              "(Feld is_ai_system)")

    for flag, cite, text in (
        ("military_or_defence_only", "Art. 2 Abs. 3",
         "Ausschließlich militärische oder Verteidigungszwecke."),
        ("research_only", "Art. 2 Abs. 6",
         "Ausschließlich wissenschaftliche Forschung und Entwicklung."),
    ):
        if getattr(f, flag):
            r.reason("Außerhalb des Anwendungsbereichs", cite, text)
            r.notes.append("Sobald das System in Verkehr gebracht oder "
                           "anders genutzt wird, neu prüfen.")
            return r.build("minimal", in_scope=False)

    if f.role is None:
        r.ask("Ist das Unternehmen Anbieter (eigenes System/eigener Name) "
              "oder Betreiber (nutzt fremdes System)? (Feld role). "
              "Bis dahin sind Pflichten beider Rollen aufgeführt.")

    r.duty("KI-Kompetenz der Beschäftigten fördern (Schulung, "
           "Einweisung); kein bestimmtes Niveau garantiert",
           "Art. 4", "Anbieter und Betreiber", DATE_ART_5)

    # Art. 5
    prohibited_since = _check_prohibitions(f, r)
    if prohibited_since:
        r.duty("System nicht in Verkehr bringen, in Betrieb nehmen oder "
               "verwenden; laufenden Einsatz sofort einstellen",
               "Art. 5 Abs. 1", "Anbieter und Betreiber",
               min(prohibited_since))
        r.notes.append("Verstöße gegen Art. 5: Geldbuße bis 35 Mio. EUR "
                       "oder 7 % des weltweiten Jahresumsatzes (Art. 99 "
                       "Abs. 3).")
        # Für verbotene Praktiken sind weitere Pflichten gegenstandslos
        r.obligations = [o for o in r.obligations
                         if o["citation"].startswith("Art. 5")]
        return r.build("verboten")

    sections = _check_annex_i(f, r)
    annex_iii = _check_annex_iii(f, r)
    transparency = _check_transparency(f, r)

    if sections or annex_iii:
        _high_risk_duties(f, r, sections, annex_iii)
        return r.build("hoch")

    if transparency:
        return r.build("begrenzt")

    r.notes.append("Keine besonderen Pflichten nach der KI-VO außer "
                   "KI-Kompetenz (Art. 4). Freiwillige Verhaltenskodizes "
                   "möglich (Art. 95). DSGVO, Produkthaftung und "
                   "Arbeitsrecht gelten unabhängig davon.")
    return r.build("minimal")
