-- Maschinenbau-Demo-Use-Cases (fiktiv).
-- ERZEUGT mit: python mcp-server/seed_demo_use_cases.py --sql
-- Nicht von Hand ändern, sondern mcp-server/demo_use_cases.py.
-- Im Supabase SQL Editor ausführen. Wiederholbar.

INSERT INTO radar.use_cases (case_id, title, department, description, intake_answers) VALUES (
  'demo-mb-01',
  'KI-Personenerkennung als Sicherheitsfunktion in Roboterzelle',
  'Entwicklung Steuerungstechnik',
  'Unsere Montage-Roboterzelle erhält statt eines Schutzzauns eine Kamera mit neuronalem Netz. Es erkennt Personen im Arbeitsbereich und stoppt oder verlangsamt den Roboter (Sicherheitsfunktion). Das Modell wird mit Felddaten nachtrainiert. Wir verkaufen die Zelle unter unserem Namen mit CE-Kennzeichnung an Kunden in der EU.',
  '{
  "company": "Muster Maschinenbau GmbH (fiktiv)",
  "produkt": "Roboterzelle RZ-500 (Maschine)",
  "ki_funktion": "Personenerkennung per Kamera und neuronalem Netz",
  "sicherheitsfunktion": "Ja, ersetzt Schutzzaun/Lichtgitter, stoppt den Roboter bei Personen",
  "lernt_weiter": "Ja, Nachtraining mit Felddaten",
  "rolle": "Wir entwickeln die KI und bringen die Maschine unter eigenem Namen in Verkehr",
  "betroffene_personen": "Bediener und Instandhalter beim Kunden",
  "biometrische_identifizierung": "Nein, nur Erkennung ''Mensch ja/nein''",
  "interaktion_mit_personen": "Nein"
}'::jsonb
)
ON CONFLICT (case_id) DO UPDATE SET title = EXCLUDED.title, department = EXCLUDED.department, description = EXCLUDED.description, intake_answers = EXCLUDED.intake_answers;

INSERT INTO radar.use_cases (case_id, title, department, description, intake_answers) VALUES (
  'demo-mb-02',
  'Predictive Maintenance mit Service-Assistent',
  'Kundendienst / Service',
  'Sensordaten (Vibration, Temperatur, Strom) unserer Werkzeugmaschinen werden von einem ML-Modell ausgewertet, das Lagerschäden vorhersagt und Wartungstermine vorschlägt. Kunden-Techniker können zusätzlich einen Chat-Assistenten auf Basis eines Sprachmodells fragen, der Wartungsanleitungen und Fehlerursachen in Textform erklärt. Das System greift nicht in die Steuerung oder Sicherheitsfunktionen ein.',
  '{
  "company": "Muster Maschinenbau GmbH (fiktiv)",
  "produkt": "Cloud-Dienst ''MB Insight'' zu unseren Werkzeugmaschinen",
  "ki_funktion": "Ausfallvorhersage per ML, Chat-Assistent (LLM)",
  "sicherheitsfunktion": "Nein, nur Wartungsplanung",
  "rolle": "Wir entwickeln und vertreiben den Dienst",
  "betroffene_personen": "Servicetechniker beim Kunden",
  "interaktion_mit_personen": "Ja, Chat-Assistent",
  "hinweis_auf_ki": "Bisher kein ausdrücklicher Hinweis",
  "personenbezogene_auswertung": "Nein, nur Maschinendaten"
}'::jsonb
)
ON CONFLICT (case_id) DO UPDATE SET title = EXCLUDED.title, department = EXCLUDED.department, description = EXCLUDED.description, intake_answers = EXCLUDED.intake_answers;

INSERT INTO radar.use_cases (case_id, title, department, description, intake_answers) VALUES (
  'demo-mb-03',
  'Optische Qualitätsprüfung von Frästeilen per Kamera',
  'Produktion / Qualitätssicherung',
  'In unserer eigenen Fertigung prüft eine Kamera mit einem zugekauften Bildverarbeitungsmodell gefräste Bauteile auf Kratzer, Grate und Maßabweichungen und sortiert Ausschuss aus. Das System bewertet nur Bauteile, nicht die Mitarbeitenden, und hat keine Sicherheitsfunktion.',
  '{
  "company": "Muster Maschinenbau GmbH (fiktiv)",
  "produkt": "Interne Prüfstation in der Fertigung",
  "ki_funktion": "Bildklassifikation gut/schlecht",
  "sicherheitsfunktion": "Nein",
  "rolle": "Wir nutzen ein zugekauftes System (Anbieter: Lieferant)",
  "betroffene_personen": "Keine; Mitarbeitende werden nicht bewertet",
  "leistungsueberwachung_mitarbeitende": "Nein",
  "interaktion_mit_personen": "Nein, nur Anzeige gut/schlecht"
}'::jsonb
)
ON CONFLICT (case_id) DO UPDATE SET title = EXCLUDED.title, department = EXCLUDED.department, description = EXCLUDED.description, intake_answers = EXCLUDED.intake_answers;

select case_id, title from radar.use_cases where case_id like 'demo-mb-%' order by case_id;
