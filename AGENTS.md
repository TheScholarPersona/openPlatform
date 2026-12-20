# Projektanweisungen für Agenten und Entwickler

Diese Datei ist die **einzige Quelle** für Projektanweisungen. `CLAUDE.md` bindet sie nur ein und enthält keine
eigenen Regeln. Änderungen an Regeln erfolgen ausschließlich hier.

## Projekt

OpenPlatform ist eine KI-gestützte Software Factory. Version 0.1 ist eine technische Basis: ein modularer Monolith
(Spring Boot) mit Camunda 8 als Orchestrierung. Überblick: `README.md`, Architektur: `docs/architecture.md`,
Entscheidungen: `docs/decisions/`.

## Sprache

- Dokumentation (Markdown unter `docs/`, README, ADRs): **Deutsch**.
- Quellcode, Bezeichner, Javadoc, Commit-Messages, Log-Meldungen, BPMN/DMN-IDs: **Englisch**.

## Build und Tests

- JDK 25 erforderlich (`JAVA_HOME`). Immer den Maven Wrapper verwenden: `./mvnw`.
- Schneller Build ohne Docker: `./mvnw verify -DskipITs` (Unit- und Architekturtests).
- Vollständig (benötigt Docker für Testcontainers): `./mvnw verify`.
- Ende-zu-Ende mit Docker Compose: `./scripts/smoke-test.sh`.
- Eine Änderung gilt erst als fertig, wenn `./mvnw verify` erfolgreich ist. Tests werden nie deaktiviert,
  übersprungen oder abgeschwächt, um einen Build grün zu machen.

## Architekturregeln (durch ArchUnit erzwungen)

Die Regeln liegen in `org.openplatform.core/org.openplatform.core.test.arch` und laufen in jedem Modul.

1. Paketstruktur je Modul: Root-Paket = öffentliche Modul-API, `api` = Client-Vertrag (View Objects, Suffix `VO`,
   nie `DTO`), `spi` = Erweiterungspunkte, `impl` = interne Implementierung, `events` = Domänenereignisse.
2. `api` und `spi` hängen nie von `impl` ab. `impl`-Pakete werden nie von anderen Modulen verwendet.
3. Keine zyklischen Abhängigkeiten zwischen Modulen.
4. Nur `org.openplatform.camunda..` verwendet die Camunda-API. Fachlogik gehört in die Fachmodule, Job Worker
   übersetzen nur zwischen Prozessvariablen und Modul-APIs.
5. `org.openplatform.factory..` (Generatoren, KI-Agenten) hängt nicht von `org.openplatform.common..` ab:
   Agenten können weder Zustände ändern noch Ergebnisse speichern noch Qualitätsprüfungen umgehen.
6. Nur `org.openplatform.ai.models..` verwendet Spring AI und Anbieter-SDKs (`com.openai..`, `com.anthropic..`);
   KI-Anbieter bleiben austauschbar (ADR-0012).
7. `org.openplatform.ai..` hängt weder von Fachmodulen (`common`, `factory`) noch von `camunda` oder `app` ab.
8. Spring-Beans in `impl` sind nicht `public`; Konstruktorinjektion, keine Feldinjektion; `@Configuration`-Klassen
   enden auf `Configuration`; Logger sind `private static final`.

## Regeln für Implementierungen

- **Idempotenz:** Jeder Job Worker muss bei mehrfacher Zustellung korrekt arbeiten (Camunda liefert mindestens
  einmal). Zustandsänderungen prüfen den aktuellen Zustand und die Prozessinstanz.
- **Fehler:** Fachliche Fehler werden als BPMN-Fehler modelliert, technische Fehler werden geworfen (Retry, danach
  Incident). REST-Fehler sind RFC-9457-Problem-Details mit stabilem `errorCode`.
- **Datenbank:** Schemaänderungen nur über neue Flyway-Migrationen (`V<n>__<modul>_<beschreibung>.sql`), bestehende
  Migrationen werden nach einem Release nie geändert. Hibernate validiert nur (`ddl-auto: validate`).
- **Prozessmodelle:** IDs in BPMN/DMN und `ProcessConstants` müssen übereinstimmen (`ProcessModelTest`). Bei
  inkompatiblen Änderungen `versionTag` erhöhen.
- **Zugangsdaten:** Niemals Zugangsdaten im Code oder in versionierten Dateien. Lokale Werte erzeugt
  `scripts/init-env.sh` in `.env` (von Git ignoriert).
- **Abhängigkeiten:** Versionen nur im Parent-POM (`org.openplatform.parent`) festlegen, keine SNAPSHOT-Plugins,
  nur frei zugängliche Repositories (Maven Central). Lizenz neuer Abhängigkeiten in `THIRD_PARTY.md` eintragen.
- **Module:** Neue Module nur bei konkretem Bedarf (ADR-0002). Neue Microservices nur mit nachgewiesenem Nutzen.
- **Entscheidungen:** Wesentliche Architekturentscheidungen als ADR in `docs/decisions/` dokumentieren.

## Kontrollierte Automatisierung (gilt besonders für KI-Agenten)

- Agenten ändern keine Berechtigungen, Architekturregeln, Qualitätsprüfungen, Tests oder CI-Konfiguration, um ihre
  eigenen Ergebnisse durchzubringen.
- Ergebnisse von Generatoren werden immer unabhängig validiert (`SpecificationValidator`/DMN), nie vom Generator
  selbst.
- Keine Veröffentlichung von Code und keine Buchung kostenpflichtiger Dienste ohne ausdrückliche Freigabe.
- KI-Ergebnisse werden immer manuell freigegeben (DMN-Regel `Rule_AiGenerated`, ADR-0013). Diese Regel, Kosten- und
  Zeitlimits sowie die Plattformregeln der Agentenlaufzeit werden nicht gelockert, um Ergebnisse durchzubringen.
- Agenten erhalten keine Werkzeuge ohne eigenes ADR mit Berechtigungskonzept. Änderungen an Arbeitsanweisungen
  (`agents/*.md`) erhöhen die `version` des Agentenprofils.
- Automatisierte Tests rufen keine echten Modellanbieter auf (Kosten, Nichtdeterminismus); sie verwenden Stubs oder
  den lokalen Fake-Server. API-Keys kommen nur aus Umgebungsvariablen.
