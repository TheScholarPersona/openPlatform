# ADR-0003: Technologie-Stack und festgelegte Versionen

- Status: Akzeptiert
- Datum: 2026-12-19
- Ergänzt durch: ADR-0012 (Spring AI 2.0.4)

## Kontext

Der Auftrag verlangt stabile, kompatible und festgelegte Versionen nach Prüfung der offiziellen
Kompatibilitätsangaben. Geprüft wurde am 19.12.2026 gegen Maven Central, die POMs der Hersteller und die offiziellen
Camunda-Distributionen.

## Entscheidung

| Technologie | Version | Begründung / Nachweis |
|---|---|---|
| Java (JDK) | 25 LTS (Temurin 25.0.5.1+2) | Vorgabe; auch Baseline von OpenWMS (`java.version` 25) |
| Maven / Wrapper | 3.9.16 / Wrapper 3.3.4 | aktuellste 3.9-Version; Wrapper mit SHA-256-Prüfung |
| Spring Boot | 4.1.4 | Camunda 8.10.14 ist gegen Spring Boot 4.1.3 gebaut (`camunda-spring-boot-starter-8.10.14.pom`); 4.1.4 ist das Patch-Release derselben Linie. OpenWMS nutzt 4.1.0 |
| Spring Framework | 7.0.x (über Boot-BOM) | |
| Camunda 8 (Engine + SDK) | 8.10.14 | aktuelles Patch-Release der Linie 8.10; `camunda-spring-boot-starter` (Alias `camunda-spring-boot-4-starter`) ist der offizielle Starter für Spring Boot 4.x |
| Camunda Process Test | 8.10.14 | gleiche Version wie Engine |
| PostgreSQL | 17.7 (Image `postgres:17.7-alpine`) | von Camunda 8.10 als RDBMS-Secondary-Storage unterstützt; JDBC-Treiber 42.7.x über Boot |
| Flyway | 12.4.0 (über Boot-BOM) + `flyway-database-postgresql` | |
| Hibernate ORM | 7.4.x (über Boot-BOM) | |
| RabbitMQ | 4.2 (Image `rabbitmq:4.2-management-alpine`), Spring AMQP 4.1.x | |
| JUnit | 6.0.x (über Boot-BOM) | |
| ArchUnit | 1.5.1 | aktuell; OpenWMS 1.4.1 |
| Spring AI (ab 0.2) | 2.0.4 | gebaut gegen Spring Boot 4.1.4, siehe ADR-0012 |
| Testcontainers | 2.0.5 (über Boot-BOM) | |
| Docker Compose | Spezifikation v2 | getestet mit Compose 5.7 |
| Basis-Image | `eclipse-temurin:25.0.5.1_2-jre` | fest gepinnt |

Alle Versionen stehen im Parent-POM bzw. in `docker-compose.yml`. Der Enforcer verlangt feste Plugin-Versionen;
`project.build.outputTimestamp` macht Archive reproduzierbar.

Camunda-Lizenz: Die Client-Bibliotheken (SDK, Starter, Process Test) stehen unter Apache 2.0. Die Engine
(`camunda/camunda`-Image: Zeebe, Operate, Tasklist) steht unter der **Camunda License 1.0**; sie erlaubt die Nutzung in
Nicht-Produktionsumgebungen (Entwicklung, Test, Staging) ohne Lizenzschlüssel. Für den Produktivbetrieb ist eine
kommerzielle Lizenz von Camunda erforderlich. OpenPlatform verteilt das Image nicht, sondern referenziert es nur.

Spätere Erweiterungen (MCP, React, Keycloak, OpenTelemetry, Prometheus, Grafana) werden mit
eigener Kompatibilitätsprüfung beim ersten Einsatz entschieden.

## Konsequenzen

- Versionssprünge erfolgen bewusst über das Parent-POM, Camunda und Spring Boot werden gemeinsam aktualisiert.
- Der produktive Einsatz von OpenPlatform mit selbst betriebenem Camunda setzt eine Camunda-Lizenz voraus
  (oder Camunda SaaS); dies ist vor Version 1.0 zu klären.
