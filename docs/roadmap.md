# Roadmap

| Version | Ziel | Status |
|---|---|---|
| 0.1 | Technische Basis und Camunda-Integration | **umgesetzt** (19.12.2026) |
| 0.2 | Erster echter KI-Agent und Anforderungsanalyse | geplant |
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
- **Agentenmodell:** Geschäftsobjekte `Agent`, `Skill`, `Tool`, `Execution`, `CostRecord`; Kosten- und Zeitlimits,
  Berechtigungen; Anbindung über Spring AI oder LangChain4j hinter dem SPI `SpecificationGenerator`.
- **Prozess:** Formular mit Anzeige der Spezifikation in Tasklist; REST-Endpunkt für Reviews.
- **Betrieb:** OpenTelemetry, Prometheus/Grafana, strukturierte Logs, Backup-Konzept für Camunda.
- **Build:** CI-Pipeline (GitHub Actions) mit `./mvnw verify` und Smoke-Test, Coverage-Profil.
- **Datenmodell:** `Specification` und `Evaluation` als eigene Geschäftsobjekte statt JSON-Spalten, sobald sie
  unabhängig vom WorkItem benötigt werden.

## Planung 0.2 (Vorschlag)

1. ADR „KI-Anbieter-Abstraktion“ (Spring AI vs. LangChain4j) nach Kompatibilitätsprüfung mit Spring Boot 4.1.
2. Modul `org.openplatform.ai.models` (Anbieter-Abstraktion, Konfiguration, Kostenerfassung).
3. Agent „Business Analyst“ als `SpecificationGenerator` mit Zeit- und Kostenlimit, Timeout als technischer Fehler.
4. Bewertung bleibt unabhängig (Validator + DMN); zusätzlich Review-Pflicht für KI-Ergebnisse per DMN-Regel.
5. Evaluationsdatensatz für Spezifikationen (Regressionstests gegen den Agenten).
