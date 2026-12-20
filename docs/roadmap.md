# Roadmap

| Version | Ziel | Status |
|---|---|---|
| 0.1 | Technische Basis und Camunda-Integration | **umgesetzt** (19.12.2026) |
| 0.2 | Erster echter KI-Agent und Anforderungsanalyse | **in Arbeit**: Agent „Business Analyst“ umgesetzt (20.12.2026) |
| 0.3 | Automatisierte Softwareentwicklung mit Git-Integration | geplant |
| 0.4 | Automatisierte Tests und Code Reviews | geplant |
| 0.5 | Automatisierte Bereitstellung und Monitoring | geplant |
| 0.6 | Wissensmanagement und Komponentenbibliothek | geplant |
| 0.7 | Factory-Portal und mehrere Technologieprofile | geplant |
| 0.8 | Automatisierte Wartung und Fehleranalyse | geplant |
| 0.9 | Kontrollierte Weiterentwicklung der Factory durch KI | geplant |
| 1.0 | Produktiv einsetzbare AI Software Factory nach technischer und betrieblicher Abnahme | geplant |

## Offene Punkte aus 0.1 (Kandidaten für 0.2)

- **Sicherheit:** Authentifizierung der REST-API (Keycloak/OIDC), Camunda mit Authentifizierung statt
  `unprotectedApi`, Client-Authentifizierung `oidc`.
- **Events:** Transaktionale Event-Outbox statt *at-most-once*-Weiterleitung an RabbitMQ (ADR-0010).
- **Agentenmodell:** ~~Kosten- und Zeitlimits, Anbindung über Spring AI hinter dem SPI `SpecificationGenerator`~~
  (0.2 umgesetzt). Offen: Geschäftsobjekte `Agent`, `Skill`, `Tool`, `Execution`, `CostRecord`, Werkzeuge mit Berechtigungen.
- **Prozess:** Formular mit Anzeige der Spezifikation in Tasklist; REST-Endpunkt für Reviews.
- **Betrieb:** OpenTelemetry, Prometheus/Grafana, strukturierte Logs, Backup-Konzept für Camunda.
- **Build:** CI-Pipeline (GitHub Actions) mit `./mvnw verify` und Smoke-Test, Coverage-Profil.
- **Datenmodell:** `Specification` und `Evaluation` als eigene Geschäftsobjekte statt JSON-Spalten, sobald sie
  unabhängig vom WorkItem benötigt werden.

## Stand 0.2

Umgesetzt (ADR-0012, ADR-0013):

1. KI-Anbieterabstraktion `ai.models` mit Spring AI 2.0.4 (OpenAI-kompatibel, Anthropic), Modellprofile mit Preisen.
2. Agentenlaufzeit `ai.agents` mit Profilen, Kosten- und Zeitlimit, Formatprüfung und Korrekturversuch.
3. Agent „Business Analyst“ als `SpecificationGenerator` (Spring-Profil `ai`), Herkunft und Kosten je Spezifikation.
4. Validator `rule-based-v2` mit Strukturprüfungen; DMN-Regel: KI-Ergebnisse immer manuell prüfen.
5. Behoben: Fehlergrund wird vom Error-Boundary-Event an den Prozess übergeben.

Offen für den Abschluss von 0.2:

- **Evaluationsdatensatz** für Spezifikationen und ein optionaler Testlauf gegen einen echten Anbieter (benötigt
  API-Key und Kostenfreigabe).
- **Anforderungsanalyse mit Rückfragen:** offene Fragen des Agenten im Review-Formular anzeigen und beantworten,
  danach erneute Analyse (Schleife im BPMN, Begrenzung der Durchläufe).
- **Review-Formular** mit Anzeige der Spezifikation und der Kosten in Tasklist.
- Geschäftsobjekte `Execution` und `CostRecord` mit eigenem Speicher und globalem Budget (pro Tag/Projekt).
