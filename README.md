# openPlatform

**OpenPlatform** ist eine KI-gestützte Software Factory: Sie nimmt fachliche Aufträge entgegen, erzeugt daraus
Spezifikationen, prüft und bewertet sie und steuert alle Schritte nachvollziehbar über Camunda 8. Ausgangspunkt der
Architektur ist [OpenWMS.org](https://github.com/openwms); fachliche Lagerlogik wurde nicht übernommen.

Version **0.2.0-SNAPSHOT**: ein modularer Monolith mit einem durchgängigen Prozess für das Geschäftsobjekt *WorkItem*
(Auftrag annehmen → Spezifikation erzeugen → validieren → per DMN bewerten → optional manuell prüfen → Ergebnis
speichern → abschließen). Die Spezifikation erzeugt entweder ein deterministischer Generator (Standard) oder – ab 0.2 –
der KI-Agent **„Business Analyst“** über ein austauschbares Sprachmodell (OpenAI-kompatibel oder Anthropic) mit
Kosten- und Zeitlimit. KI-Ergebnisse werden unabhängig validiert und immer manuell freigegeben.

## Schnellstart

Voraussetzungen: JDK 25, Docker mit Compose v2, `openssl`.

```bash
./scripts/init-env.sh          # erzeugt .env mit zufälligen lokalen Zugangsdaten
./mvnw verify                  # Build, Unit-, Architektur- und Integrationstests (Docker erforderlich)
docker compose up -d --build --wait
curl -s -X POST http://localhost:8080/api/v1/work-items \
  -H 'Content-Type: application/json' -H 'Idempotency-Key: demo-1' \
  -d '{"title":"Kundenportal","description":"Kunden sollen Rechnungen herunterladen können.","acceptanceCriteria":["Rechnungen werden als PDF angezeigt"]}'
curl -s http://localhost:8080/api/v1/work-items/<id>
curl -s http://localhost:8080/actuator/health
./scripts/smoke-test.sh        # automatisierter Ende-zu-Ende-Test mit Bericht
```

KI-Agent aktivieren (optional, verursacht bei kommerziellen Anbietern Kosten): siehe
[Installation, Abschnitt KI-Agent](docs/installation.md#ki-agent-business-analyst-aktivieren-optional-ab-02).

Camunda Operate/Tasklist: <http://localhost:8088/operate> bzw. <http://localhost:8088/tasklist> (Benutzer und Passwort aus `.env`). Details:
[Installation](docs/installation.md).

## Aufbau

| Modul | Inhalt |
|---|---|
| `org.openplatform.parent` | Parent-POM mit allen Versionen und Build-Regeln |
| `org.openplatform.core` | `core.util` (Ausnahmen, Problem Details), `core.test.arch` (ArchUnit-Regeln) |
| `org.openplatform.common` | `common.workitems`: WorkItem, REST-API, Persistenz, Outbox, Events |
| `org.openplatform.ai` | `ai.models`: anbieterneutraler Modellzugriff (Spring AI); `ai.agents`: Agentenprofile und kontrollierte Laufzeit |
| `org.openplatform.factory` | `factory.requirements`: Spezifikationserzeugung (deterministisch oder Agent) und unabhängige Validierung |
| `org.openplatform.camunda` | `camunda.integration`: BPMN, DMN, Formular, Job Worker, Prozessstart |
| `org.openplatform.app` | Spring-Boot-Anwendung, Konfiguration, Integrationstests |

## Dokumentation

- [Architektur](docs/architecture.md)
- [OpenWMS-Analyse und Übernahmeentscheidungen](docs/openwms-baseline.md)
- [Installation](docs/installation.md) · [Entwicklung](docs/development.md) · [Roadmap](docs/roadmap.md)
- [Architekturentscheidungen (ADRs)](docs/decisions/README.md)
- [Testbericht 0.1](docs/reports/test-report-0.1.md) · [Abschlussbericht 0.1](docs/reports/abschlussbericht-0.1.md)
- [Testbericht 0.2](docs/reports/test-report-0.2.md) · [Zwischenbericht 0.2](docs/reports/zwischenbericht-0.2.md)
- [Projektregeln für Entwickler und KI-Agenten](AGENTS.md)
- [Drittanbieter und Lizenzen](THIRD_PARTY.md)

## Lizenz

Apache License 2.0, siehe [LICENSE](LICENSE) und [NOTICE](NOTICE). Die Camunda-Engine (`camunda/camunda`) steht unter
der Camunda License 1.0 und ist nur für Nicht-Produktionsumgebungen kostenfrei.
