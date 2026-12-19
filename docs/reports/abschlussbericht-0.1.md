# Abschlussbericht OpenPlatform 0.1

Datum: 19.12.2026 · Branch: `claude/jolly-fermat-gorcvp`

## Ergebnis

Version 0.1 ist umgesetzt. **Alle 14 Abnahmekriterien sind erfüllt** und durch automatisierte Tests nachgewiesen
(Unit-, Architektur-, Integrations- und Smoke-Tests). Ein Hindernis, das die Abnahme verhindert, gibt es nicht.
Einschränkungen stehen am Ende dieses Berichts.

## Abnahmekriterien und Nachweise

| # | Kriterium | Status | Nachweis |
|---|---|---|---|
| 1 | Build mit dem Maven Wrapper | erfüllt | `./mvnw -B clean verify` → BUILD SUCCESS; Smoke-Test „Build mit Maven Wrapper“ |
| 2 | Infrastruktur lokal startbar | erfüllt | `docker compose up --wait` (PostgreSQL, RabbitMQ, Camunda, Anwendung) mit Healthchecks; Smoke-Test |
| 3 | PostgreSQL erreichbar | erfüllt | Smoke-Test prüft beide Datenbanken; Flyway-Migration und Hibernate-Validierung beim Start |
| 4 | Camunda läuft tatsächlich | erfüllt | Smoke-Test: Topologie über die REST-API, Version 8.10.14, 1 Broker; Health-Komponente `camundaClient` UP |
| 5 | BPMN bereitgestellt | erfüllt | Smoke-Test: Prozessdefinition `openplatform-work-item-processing` und DMN abfragbar; `ProcessModelTest` |
| 6 | Auftrag über REST anlegbar | erfüllt | `POST /api/v1/work-items` → 201 (Smoke-Test, `WorkItemProcessIT`) |
| 7 | Camunda-Prozess wird gestartet | erfüllt | `processInstanceKey` im WorkItem, Instanz in Camunda abfragbar |
| 8 | Java Worker werden ausgeführt | erfüllt | Status COMPLETED mit erzeugter Spezifikation (3 Anforderungen) und DMN-Entscheidung APPROVED |
| 9 | Ergebnis persistent gespeichert | erfüllt | Smoke-Test liest die Zeile direkt aus PostgreSQL |
| 10 | Auftragsstatus abfragbar | erfüllt | `GET /api/v1/work-items/{id}` |
| 11 | Neustart ohne Datenverlust | erfüllt | Smoke-Test: `docker compose down`/`up`, WorkItem und Camunda-Instanz danach unverändert |
| 12 | Architekturtests erfolgreich | erfüllt | 14 ArchUnit-Regeln in jedem Modul + 6 modulübergreifende Regeln, alle grün |
| 13 | Vollständiger Ablauf automatisiert getestet | erfüllt | `WorkItemProcessIT` (9 Szenarien inkl. Fehlerfälle) und `scripts/smoke-test.sh` |
| 14 | Installationsanleitung reproduzierbar | erfüllt (mit Einschränkung) | Das Smoke-Test-Skript automatisiert exakt die Schritte aus `docs/installation.md`. Ausgeführt in einem Linux-Container, nicht auf einem zweiten, frischen Rechner |

Testzahlen: siehe [Testbericht](test-report-0.1.md). 139 Testausführungen, 0 Fehler. Smoke-Test: 13 von 13
bestanden.

## Was umgesetzt wurde

1. **Bestandsaufnahme und OpenWMS-Analyse:** 5 von 7 genannten Repositories geklont und analysiert, zusätzlich zwei
   `*.lib`-Repositories. Die Entscheidung je Komponente (übernehmen, anpassen, neu, weglassen) steht in
   `docs/openwms-baseline.md`.
2. **Versionen und Kompatibilität:** Java 25, Spring Boot 4.1.4 und Camunda 8.10.14 (gebaut gegen Boot 4.1.3).
   Die übrigen Versionen und die Lizenzprüfung stehen in ADR-0003.
3. **Projektstruktur:** Parent-POM, Maven Wrapper, modularer Monolith mit 6 Modulen. Die Paketkonvention
   `api`/`spi`/`impl`/`events` kommt aus OpenWMS.
4. **WorkItem:** Statusmodell, REST-API, Idempotency-Key, Persistenz mit Flyway, Transactional Outbox für den
   Prozessstart, RabbitMQ-Statusereignisse, RFC-9457-Fehler.
5. **Camunda 8:** BPMN mit Message Start, Service Tasks, Business Rule Task (DMN), User Task mit Formular und
   Timer, Error Boundary Events, Retries, `versionTag`. Dazu idempotente Java Job Worker.
6. **Software-Factory-Kern:** deterministische Spezifikationserzeugung hinter dem SPI `SpecificationGenerator`.
   Die regelbasierte Validierung ist davon unabhängig, die Bewertung trifft eine DMN-Tabelle.
7. **Kontrollierte Automatisierung:** ArchUnit verhindert, dass das Factory-Modul (künftige KI-Agenten) Zustände
   ändert oder Camunda verwendet. Die Regeln für Agenten stehen in `AGENTS.md`.
8. **Betrieb:** Dockerfile (non-root, Healthcheck) und Docker Compose. Zugangsdaten erzeugt
   `scripts/init-env.sh`, im Repository liegen keine Passwörter. Dazu das Smoke-Test-Skript mit Markdown-Bericht.
9. **Dokumentation:** README, AGENTS.md (einzige Regelquelle), CLAUDE.md (bindet sie nur ein), Architektur,
   OpenWMS-Analyse, Installation, Entwicklung, Roadmap, 11 ADRs, THIRD_PARTY.md, dieser Bericht.

## Während der Umsetzung behobene Fehler

| Problem | Ursache | Lösung |
|---|---|---|
| Bean-Namenskonflikt beim Start | eigener `ProblemDetailsExceptionHandler` kollidierte mit Spring Boot | umbenannt in `OpenPlatformExceptionHandler` |
| Schema-Validierung schlug fehl | `CHAR(64)` gegen `VARCHAR` in der Entität | Migration auf `VARCHAR(64)` (vor dem ersten Release) |
| Camunda lehnte BPMN ab | `documentation` stand nach `extensionElements` | Reihenfolge korrigiert, `ProcessModelTest` ergänzt |
| Worker liefen nicht | Camunda-SDK ruft Worker per Reflection auf, Klasse war package-private | Worker-Klassen `public` (in ADR-0005 dokumentiert) |
| AMQP-Nachrichten nicht lesbar | Java-Klassenname als Typ-ID | sprachneutrale Typ-ID `openplatform.work-item.status-changed` |
| Enforcer-Regel brach den Build | Spring 7 benötigt `commons-logging` | Verbot entfernt |
| Vorrangfehler in einer ArchUnit-Regel | `.and().or()`-Verkettung | Regel auf `areMetaAnnotatedWith(Component)` umgestellt |

## Einschränkungen und offene Punkte

- **Nicht verfügbare Repositories:** `org.openwms.configuration` und `org.openwms.gateway` sind nicht öffentlich
  zugänglich (Git verlangt Zugangsdaten). Sie werden für den modularen Monolithen nicht benötigt (ADR-0002).
- **Camunda-Lizenz:** Die Engine steht unter der Camunda License 1.0. Für Entwicklung und Test ist sie kostenfrei,
  **für den Produktivbetrieb ist eine kommerzielle Lizenz nötig.** Das ist vor einem produktiven Einsatz zu klären.
- **Keine Authentifizierung** der REST-API in 0.1. Die Ports sind in Compose an `127.0.0.1` gebunden, und
  Camunda läuft lokal mit Basic Auth. Keycloak/OIDC ist in der Roadmap vorgesehen.
- **Statusereignisse at-most-once** (ADR-0010). Kein Prozessschritt hängt davon ab.
- **Idempotency-Keys** werden unbegrenzt aufbewahrt.
- **Kein echter KI-Agent:** Die Spezifikation wird bewusst deterministisch erzeugt (Auftrag 0.1). Die Schnittstelle
  ist vorbereitet; geplant ist der erste Agent in 0.2.
- **Testumgebung:** Gebaut und getestet wurde nur unter Linux. Das JDK 25 (Temurin) wurde nach `/opt/jdk`
  installiert, weil im Container nur Java 21 vorhanden war.
- Es wurde kein Code veröffentlicht und kein kostenpflichtiger Dienst gebucht. Der Quellcode liegt nur auf dem
  Arbeitsbranch des Projekt-Repositorys.

## Nächste Schritte (Version 0.2)

Siehe `docs/roadmap.md`: erster echter KI-Agent hinter `SpecificationGenerator` mit Kosten- und Zeitlimits,
Agentenprofilen und Protokollierung; Anforderungsanalyse mit Rückfragen über User Tasks; Authentifizierung;
transaktionale Event-Outbox.
