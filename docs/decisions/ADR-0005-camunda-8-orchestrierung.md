# ADR-0005: Camunda 8 als Orchestrierung, Trennung von Fachlogik

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

Camunda ist integraler Bestandteil und orchestriert die Entwicklungs- und Betriebsprozesse. Fachlogik soll von der
Camunda-Implementierung getrennt sein; Jobs werden mindestens einmal zugestellt.

## Entscheidung

- **Engine:** Camunda 8.10 Orchestration Cluster (`camunda/camunda`), lokal per Docker Compose. Als Secondary Storage
  dient PostgreSQL (`camunda.data.secondary-storage.type: rdbms`) in einer eigenen Datenbank derselben
  PostgreSQL-Instanz. Elasticsearch entfällt damit.
- **Client:** offizieller `camunda-spring-boot-starter` mit `@JobWorker`, `@Deployment`; REST wird gegenüber gRPC
  bevorzugt (Standard des SDK).
- **Modelle:** BPMN `openplatform-work-item-processing`, DMN `openplatform-specification-evaluation`, Formular
  `openplatform-specification-review` im Modul `camunda.integration`. Verwendete Elemente: Message Start Event,
  Service Tasks, Business Rule Task, User Task (Camunda User Task) mit Timer-Boundary-Event, Error-Boundary-Events,
  Exclusive Gateways.
- **Trennung:** Nur `org.openplatform.camunda..` darf die Camunda-API verwenden (ArchUnit). Worker lesen Variablen,
  rufen Modul-APIs auf und übersetzen Ausnahmen; Fachregeln (z. B. `WorkItemOutcomePolicy`, Validierung) liegen in
  den Fachmodulen. Die Bewertungsregel ist bewusst als DMN modelliert, damit Fachverantwortliche sie ohne Codeänderung
  anpassen können.
- **Versionierung:** `versionTag` im BPMN, Deployment beim Start; Camunda versioniert nur bei Inhaltsänderungen.
- **Retries:** `retries` je Service Task (3–5), Backoff 5 s (`camunda.client.worker.defaults.retry-backoff`), danach
  Incident.

## Konsequenzen

- Prozesse sind in Operate sichtbar und nachvollziehbar, Reviews laufen über Tasklist.
- Worker müssen idempotent sein (ADR-0008).
- Lizenz der Engine siehe ADR-0003 (Camunda License 1.0, Produktivbetrieb lizenzpflichtig).
- Der Camunda-SDK ruft Worker-Methoden per Reflection auf; Worker-Klassen müssen deshalb `public` sein.
