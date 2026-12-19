# Drittanbieter-Komponenten und Lizenzen

OpenPlatform selbst steht unter der Apache License 2.0 (`LICENSE`, `NOTICE`). Diese Übersicht nennt die direkt
verwendeten Komponenten. Transitive Abhängigkeiten ergeben sich aus `./mvnw dependency:tree`; ihre Lizenzen sind vor
einer Weitergabe von Binärartefakten erneut zu prüfen. Stand: 19.12.2026.

## Übernommener bzw. abgeleiteter Quellcode

| Herkunft | Lizenz | Verwendung |
|---|---|---|
| OpenWMS.org (`org.openwms.parent`, `org.openwms.core.test.arch`, `org.openwms.common.service`), Copyright The Open Warehouse Management System Project | Apache 2.0 | Struktur des Parent-POMs, ArchUnit-Regeln (`GlobalRules`, `SpringRules`, `PresentationRules`, `ArchConstants`), Muster der Event-Propagatoren. Abgeleitete Dateien tragen den Original-Copyright-Hinweis und einen Änderungsvermerk. Details: `docs/openwms-baseline.md` |
| Apache Maven Wrapper (`mvnw`, `mvnw.cmd`) | Apache 2.0 | Build |

## Bibliotheken (Maven Central)

| Komponente | Version | Lizenz | Zweck |
|---|---|---|---|
| Spring Boot, Spring Framework, Spring Data JPA, Spring AMQP | 4.1.4 / 7.0.x / über BOM | Apache 2.0 | Anwendungsrahmen |
| Camunda Spring Boot Starter, Camunda Java Client | 8.10.14 | Apache 2.0 | Job Worker, Deployment, Nachrichten |
| Camunda Process Test (Spring) | 8.10.14 | Apache 2.0 (Testbibliothek; startet zur Testzeit das Camunda-Image, siehe unten) | Prozesstests |
| Hibernate ORM | 7.4.x | Apache 2.0 | JPA |
| Flyway (Core, PostgreSQL) | 12.4.0 | Apache 2.0 (Community Edition) | Migrationen |
| PostgreSQL JDBC Driver | 42.7.x | BSD-2-Clause | Datenbanktreiber |
| Jackson | 3.x und 2.x | Apache 2.0 | JSON |
| SLF4J API | über BOM | MIT | Logging-Fassade |
| Jakarta Servlet API | über BOM | EPL 2.0 / GPLv2 mit Classpath Exception | Servlet-Schnittstelle (`provided`) |
| Micrometer | über BOM | Apache 2.0 | Actuator-Metriken |
| Jakarta Validation / Hibernate Validator | über BOM | Apache 2.0 | Eingabevalidierung |
| ArchUnit | 1.5.1 | Apache 2.0 | Architekturtests |
| JUnit Jupiter | 6.0.x | EPL 2.0 | Tests |
| AssertJ | über BOM | Apache 2.0 | Tests |
| Mockito | über BOM | MIT | Tests |
| Testcontainers | 2.0.5 | MIT | Integrationstests |
| Awaitility | über BOM | Apache 2.0 | Integrationstests |

## Laufzeit-Images (werden nur referenziert, nicht weitergegeben)

| Image | Lizenz | Hinweis |
|---|---|---|
| `camunda/camunda:8.10.14` | **Camunda License 1.0** | Kostenlos für Entwicklung, Test und andere Nicht-Produktionsumgebungen. **Produktiver Einsatz erfordert eine kommerzielle Lizenz** von Camunda (oder Camunda SaaS). Siehe ADR-0003/ADR-0005 |
| `postgres:17.7-alpine` | PostgreSQL License (Image enthält weitere OSS-Lizenzen) | Datenbank |
| `rabbitmq:4.2-management-alpine` | MPL 2.0 | Messaging |
| `eclipse-temurin:25.0.5.1_2-jre` | GPLv2 mit Classpath Exception | Basis-Image der Anwendung |

## Werkzeuge

| Werkzeug | Lizenz |
|---|---|
| Eclipse Temurin JDK 25 | GPLv2 mit Classpath Exception |
| Apache Maven 3.9.16 und Plugins | Apache 2.0 |
| Docker Engine / Compose | Apache 2.0 |
