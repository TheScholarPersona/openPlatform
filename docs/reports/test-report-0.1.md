# Testbericht OpenPlatform 0.1

Datum: 19.12.2026 · Umgebung: Linux-Container, Temurin JDK 25.0.5.1+2, Maven 3.9.16 (Wrapper), Docker 29.9.3,
Compose v2. Alle Tests wurden tatsächlich ausgeführt.

## Zusammenfassung

| Ebene | Ausgeführt | Bestanden | Fehlgeschlagen | Nicht ausführbar |
|---|---|---|---|---|
| Unit-Tests | 52 | 52 | 0 | 0 |
| Architekturtests (ArchUnit, 14 Regeln × 5 Module + 6 modulübergreifend) | 76 | 76 | 0 | 0 |
| Prozessmodelltests | 2 | 2 | 0 | 0 |
| Integrationstests (Testcontainers + Camunda Process Test) | 9 | 9 | 0 | 0 |
| Smoke-Test (Docker Compose, Ende-zu-Ende) | 13 Prüfungen | 13 | 0 | 0 |

`./mvnw -B clean verify` im Wurzelverzeichnis: **BUILD SUCCESS** (Dauer 1:32 min, letzter Lauf nach allen Änderungen), 139 Testausführungen,
0 Fehler, 0 übersprungen, keine Maven-Warnungen.

## Details nach Modul (`./mvnw verify`)

| Modul | Testklassen | Tests |
|---|---|---|
| `core.util` / `core.test.arch` | `HashingTest`, Regeln `GlobalRules` (6), `ModuleRules` (4), `SpringRules` (3), `PresentationRules` (1) | 16 |
| `common.workitems` | `WorkItemTest` (16), `WorkItemOutcomePolicyTest` (7), `WorkItemServiceImplTest` (5), `ProcessStartDispatcherTest` (4), Regeln (14) | 46 |
| `factory.requirements` | `DeterministicSpecificationGeneratorTest` (4), `RuleBasedSpecificationValidatorTest` (4), `SpecificationServiceImplTest` (3), Regeln (14) | 25 |
| `camunda.integration` | `ProcessModelTest` (2), `WorkItemJobWorkersTest` (5), `SpecificationJobWorkersTest` (1), `CamundaProcessStartPublisherTest` (1), Regeln (14) | 23 |
| `app` (Surefire) | `ApplicationArchitectureTest` (6), Regeln (14) | 20 |
| `app` (Failsafe) | `WorkItemProcessIT` | 9 |

### Integrationstests `WorkItemProcessIT`

Laufen gegen PostgreSQL 17.7 und RabbitMQ 4.2 (Testcontainers) sowie eine von Camunda Process Test gestartete
Camunda-8.10.14-Engine. Dauer: 49 s.

| Test | Nachweis |
|---|---|
| `shouldProcessExampleOrderToCompletion` | Beispielauftrag durchläuft den Prozess bis COMPLETED/APPROVED, Prozessinstanz abgeschlossen, Statusereignisse in RabbitMQ |
| `shouldRejectOrderWithoutAcceptanceCriteria` | Validierungsfehler → DMN REJECTED → Status REJECTED |
| `shouldCompleteAfterManualApproval` | Bewertung REVIEW → User Task → Freigabe → COMPLETED |
| `shouldRejectWhenReviewTimesOut` | Timer am User Task (Zeit per `increaseTime` vorgestellt) → REJECTED |
| `shouldCreateIdempotentlyWithIdempotencyKey` | 201 / 200 + `Idempotent-Replayed`, 409 bei abweichendem Inhalt, ein Datensatz |
| `shouldIgnoreDuplicateProcessStarts` | doppelte Startnachricht und zweite Instanz bewirken keine zweite Verarbeitung |
| `shouldRetryProcessStartWhenEngineIsUnavailable` | simulierter Engine-Ausfall → Retry über Outbox → Verarbeitung |
| `shouldRecoverPendingStartAfterCrashBetweenCommitAndProcessStart` | committeter Auftrag ohne Start (Absturz simuliert) wird vom Poller gestartet |
| `shouldAnswerWithProblemDetails` | 404 und 400 als RFC 9457 mit `errorCode` |

## Smoke-Test (`./scripts/smoke-test.sh`)

Zweimal ausgeführt, zuletzt nach der letzten Änderung am `Dockerfile` (Lauf `20261219T211831Z`): 13 bestanden,
0 fehlgeschlagen, 0 nicht ausführbar.

| Prüfung | Ergebnis |
|---|---|
| Docker verfügbar | PASS |
| Build mit Maven Wrapper | PASS |
| Infrastruktur gestartet (`docker compose up --wait`) | PASS |
| PostgreSQL erreichbar (Datenbanken `openplatform`, `camunda`) | PASS |
| Camunda läuft (8.10.14, 1 Broker) | PASS |
| BPMN/DMN bereitgestellt | PASS |
| Anwendung gesund (`/actuator/health` = UP inkl. camundaClient, db, rabbit) | PASS |
| Auftrag anlegen (201) | PASS |
| Prozess gestartet (processInstanceKey vorhanden) | PASS |
| Worker ausgeführt, Ergebnis COMPLETED/APPROVED, Camunda-Instanz COMPLETED | PASS |
| Ergebnis persistent (Datenbankzeile) | PASS |
| Idempotenz über die Container-Instanz | PASS |
| Neustart (`docker compose down`/`up`) ohne Datenverlust | PASS |

## Nicht abgedeckt

- Last- und Dauertests, Mehrinstanzbetrieb der Anwendung (der Poller ist dafür ausgelegt, aber nicht getestet).
- Ausfall von RabbitMQ während der Verarbeitung (Events sind *at-most-once*, ADR-0010).
- Authentifizierung (in 0.1 nicht vorhanden, siehe Roadmap).
- Builds unter Windows (`mvnw.cmd`) und macOS.

## Wiederholen

```bash
./mvnw verify                 # alle Tests (Docker erforderlich)
./mvnw verify -DskipITs       # ohne Docker
./scripts/smoke-test.sh       # Ende-zu-Ende, Bericht in smoke-results/
```
