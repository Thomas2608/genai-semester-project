# Andreas – Datenbank und Teamzugriff v1

Stand vom 26. November 2026:

- PostgreSQL 16 läuft auf dem Surface unter Ubuntu 24.04 (WSL 2).
- Die Projektdatenbank heißt `compliance_radar`. Das SQL-Startskript wurde importiert, das Schema `radar` eingerichtet und die Erweiterung `vector` (pgvector) aktiviert.
- Zwei fiktive HR-Fälle wurden geladen und abgefragt: `demo-hr-01` („Stellenanzeigen entwerfen“) und `demo-hr-02` („Bewerbungen vorsortieren“).
- Der PostgreSQL-Port `5432` wurde über Tailscale Serve für das Team erreichbar gemacht. Thomas hat den Datenbankzugriff erfolgreich getestet.
- Thomas, Micha und Oltion erhielten eigene PostgreSQL-Konten sowie Lese- und Schreibrechte im Projektschema. Tailscale-Zugriff und PostgreSQL-Anmeldung sind getrennt.

## Lokaler Funktionstest

Im Ubuntu-Terminal auf dem Datenbankrechner:

```sh
pg_isready -h 127.0.0.1 -p 5432
psql -h 127.0.0.1 -U radar_app -d compliance_radar \
  -c 'SELECT case_id, title FROM radar.use_cases ORDER BY case_id;'
```

Beim ersten Befehl wird `accepting connections` erwartet. Die zweite Abfrage
verwendet die lokale Projektrolle und fragt das Passwort interaktiv ab.
Teammitglieder verwenden stattdessen den separat mitgeteilten Tailscale-Host
und ihren eigenen PostgreSQL-Benutzer. Zugangsdaten kommen nicht in GitHub.

## Noch offen

EU-Textpassagen importieren und den Abruf über den echten n8n/MCP-Ablauf
testen. Die separate n8n-Demo v1 simuliert diese Schritte mit fiktiven Daten.
