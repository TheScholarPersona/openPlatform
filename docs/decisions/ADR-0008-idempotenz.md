# ADR-0008: Idempotenz von API und Job Workern

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

Clients wiederholen Anfragen bei Zeitüberschreitungen, Camunda stellt Jobs mindestens einmal zu.

## Entscheidung

- **Auftragserstellung:** optionaler Header `Idempotency-Key` (max. 100 Zeichen). Gespeichert werden Schlüssel
  (Unique-Constraint) und SHA-256 des normalisierten Inhalts. Gleicher Schlüssel + gleicher Inhalt → `200 OK` mit
  dem bestehenden WorkItem und `Idempotent-Replayed: true`; anderer Inhalt → `409` mit `IDEMPOTENCY_KEY_REUSED`.
  Gleichzeitige Anfragen werden über die Constraint-Verletzung erkannt und als Wiederholung beantwortet.
  Ohne Schlüssel wird immer ein neues WorkItem angelegt.
- **Worker:** Zustandsänderungen prüfen Status und gebundene Prozessinstanz (`startProcessing`, `finish`). Eine
  Wiederholung mit gleichem Ergebnis ist wirkungslos; ein widersprüchlicher Aufruf ist ein BPMN-Fehler.
  Erzeugung und Validierung sind seiteneffektfrei und deterministisch.
- **Datenbank:** optimistisches Locking (`@Version`) schützt vor parallelen Änderungen.

## Konsequenzen

- Schlüssel werden in 0.1 unbegrenzt aufbewahrt (kein Ablauf). Eine Aufbewahrungsfrist kann später ergänzt werden.
