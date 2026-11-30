# AI Compliance Radar – n8n-Demo v1

Andreas hat n8n bereits in Docker eingerichtet. Den Demo-Workflow könnt ihr
direkt in dieser Instanz importieren. Die Compose-Datei ist optional: Sie ist
für Teammitglieder gedacht, die eine eigene lokale Instanz brauchen.

## Workflow in einer bestehenden Instanz testen

1. In n8n einen neuen Workflow öffnen.
2. Oben rechts im Menü **… → Import from File** wählen und
   [compliance-radar-mock-v1.json](workflows/compliance-radar-mock-v1.json) importieren.
3. **Execute workflow** klicken und die Ausgabe des letzten Knotens prüfen.
   Erwartet werden der Fall `demo-n8n-01`, `mode: "mock"`,
   `status: "needs_human_review"` und der Quellenplatzhalter
   `mock-source-01`.

Der Workflow verwendet einen fiktiven HR-Fall und stellt die drei späteren
Schnittstellen nach: MCP liefert den Fall, PostgreSQL liefert eine
Beispielpassage und Ollama liefert eine vorgefertigte Beispielausgabe.
Die Ausgabe enthält keine echte rechtliche Einordnung. Es werden keine
externen Dienste aufgerufen und keine Daten in die Projektdatenbank geschrieben.

Wenn die echten Schnittstellen bereitstehen, können die Mock-Knoten einzeln
durch die jeweiligen Aufrufe ersetzt werden. Vor dem Hochladen von
Workflow-Exporten in das öffentliche Repo Zugangsdaten, Token und interne
Adressen entfernen.

## Optional: separate lokale Instanz starten

Docker Desktop bzw. Docker Engine mit dem Compose-Plugin starten. Dann im
Hauptverzeichnis des Git-Repos ausführen:

```sh
docker compose -f n8n/compose.v1.yaml up -d
docker compose -f n8n/compose.v1.yaml ps
```

[http://localhost:5679](http://localhost:5679) öffnen und beim ersten Start
das lokale n8n-Konto anlegen. Der Port ist nur auf dem eigenen Rechner
erreichbar. n8n speichert seine Workflows und Einstellungen im eigenen
Docker-Volume.

Zum Stoppen:

```sh
docker compose -f n8n/compose.v1.yaml down
```

Das Datenvolume bleibt beim Stoppen erhalten.
