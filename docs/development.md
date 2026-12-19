# Entwicklung

Verbindliche Regeln stehen in `AGENTS.md`. Diese Seite erklärt das Vorgehen.

## Build-Befehle

| Zweck | Befehl | Docker nötig |
|---|---|---|
| Kompilieren, Unit- und Architekturtests | `./mvnw verify -DskipITs` | nein |
| Vollständig inkl. Integrationstests | `./mvnw verify` | ja (Testcontainers) |
| Nur ein Modul (mit Abhängigkeiten) | `./mvnw verify -pl org.openplatform.app -am` | je nach Modul |
| Jar ohne Tests | `./mvnw -DskipTests package` | nein |
| Ende-zu-Ende | `./scripts/smoke-test.sh` | ja |

Der Enforcer bricht ab, wenn kein JDK 25 oder Maven < 3.9.9 verwendet wird oder ein Plugin keine feste Version hat.

## Tests

| Art | Ort | Werkzeug |
|---|---|---|
| Unit-Tests (`*Test`) | jedes Modul | JUnit 6, AssertJ, Mockito |
| Architekturtests (`*Rules`) | aus `core.test.arch`, automatisch in jedem Modul | ArchUnit |
| Modulübergreifende Architekturtests | `ApplicationArchitectureTest` | ArchUnit |
| BPMN-Schema und Konsistenz mit `ProcessConstants` | `ProcessModelTest` | Zeebe BPMN Model |
| Integrationstests (`*IT`) | `WorkItemProcessIT` | Spring Boot Test, Camunda Process Test (echte Engine im Container), Testcontainers PostgreSQL/RabbitMQ |
| Smoke-Test | `scripts/smoke-test.sh` | Docker Compose, curl, jq |

`WorkItemProcessIT` deckt ab: Genehmigung, Ablehnung, manuelle Freigabe, Review-Timeout (Zeitsteuerung der Engine),
idempotente Erstellung, doppelte Prozessstarts, Ausfall der Engine beim Start, Absturz zwischen Commit und
Prozessstart, Problem Details.

## Ein neues Modul anlegen

1. Nur bei konkretem Bedarf (ADR-0002). Ort gemäß Zielstruktur, z. B. `org.openplatform.common/org.openplatform.common.projects`.
2. POM mit Parent `org.openplatform.parent` (relativer Pfad), Modul im Aggregator eintragen, Version im
   `dependencyManagement` des Parents ergänzen.
3. Paketkonvention Root/`api`/`spi`/`impl`/`events` einhalten. `core.test.arch` als Testabhängigkeit eintragen, damit
   die Architekturregeln laufen.
4. Abhängigkeitsrichtung prüfen: Fachmodule dürfen nicht von `camunda` oder `app` abhängen.

## Einen Prozessschritt hinzufügen

1. Fachlogik im Fachmodul implementieren und testen (ohne Camunda).
2. BPMN ändern (Camunda Modeler oder Editor), Job-Typ als Konstante in `ProcessConstants` ergänzen.
3. Worker im Camunda-Modul: Variablen lesen, Modul-API aufrufen, fachliche Fehler als BPMN-Fehler werfen.
   Idempotenz bei mehrfacher Zustellung sicherstellen.
4. Bei inkompatiblen Änderungen `versionTag` im BPMN erhöhen. Laufende Instanzen bleiben auf der alten Version;
   Worker müssen alte Versionen weiterhin bedienen, solange Instanzen laufen.
5. `WorkItemProcessIT` erweitern.

## Einen Spezifikationsgenerator (z. B. KI-Agent) hinzufügen

1. `SpecificationGenerator` implementieren (eigenes Modul oder `factory.requirements`), als Spring Bean registrieren.
2. Eindeutigen `name()` vergeben und per `OPENPLATFORM_SPECIFICATION_GENERATOR` auswählen.
3. Vertrag beachten: keine Seiteneffekte, technische Fehler werfen (Retry), fachliche Fehler als
   `SpecificationGenerationException`. Das Ergebnis wird unabhängig validiert, der Generator kann das nicht ändern.

## Datenbankmigrationen

- Neue Datei `V<nächste Nummer>__<modul>_<beschreibung>.sql` im Modul unter `src/main/resources/db/migration`.
- Versionsnummern sind global eindeutig über alle Module.
- Ausgelieferte Migrationen nie ändern; Korrekturen als neue Migration.

## Codekonventionen

- Java 25, Records für Werttypen, Konstruktorinjektion, `Optional` für optionale Getter.
- Lizenzkopf (Apache 2.0) in jeder Java-Datei; abgeleitete OpenWMS-Dateien behalten den Original-Copyright-Hinweis.
- Logger `private static final`, Meldungen auf Englisch, IDs in eckigen Klammern (`WorkItem [id]`).
