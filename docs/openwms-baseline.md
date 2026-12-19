# OpenWMS.org als technischer Ausgangspunkt

Stand der Analyse: 19.12.2026. Referenzverzeichnis (außerhalb des Repositorys): `/home/user/openwms/`.

## 1. Verfügbarkeit der Repositories

| Repository | Verfügbar | Commit (Datum) | Bemerkung |
|---|---|---|---|
| `openwms/org.openwms` | ja | `9d263bf` (13.07.2026) | Root-Projekt, Doku, Modul `org.openwms.core.util`, Version 4.1.0-SNAPSHOT |
| `openwms/org.openwms.parent` | ja | `52a8829` (13.07.2026) | Parent-POM Version 28.1 |
| `openwms/org.openwms.configuration` | **nein** | – | `git clone` verlangt Anmeldung: nicht öffentlich oder nicht vorhanden |
| `openwms/org.openwms.gateway` | **nein** | – | wie oben |
| `openwms/org.openwms.core.preferences` | ja | `5405e90` (02.10.2026) | Nur Starter; Implementierung liegt in `...preferences.lib` |
| `openwms/org.openwms.core.test.arch` | ja | `5b73b68` (22.02.2026) | ArchUnit-Regeln |
| `openwms/org.openwms.common.service` | ja | `fc7edd4` (21.03.2026) | Nur Starter; Implementierung liegt in `...common.service.lib` |

Zusätzlich geklont, weil die Service-Repositories nur Starter enthalten:

| Repository | Commit (Datum) |
|---|---|
| `openwms/org.openwms.core.preferences.lib` | `24f3068` (02.10.2026) |
| `openwms/org.openwms.common.service.lib` | `a6566d7` (22.02.2026) |

Für Konfigurationsserver und Gateway gibt es deshalb keine Codebasis. Beides wird in 0.1 nicht benötigt (ein
Prozess, keine verteilten Dienste, siehe ADR-0002).

## 2. Analyse

### Maven Parent POM (`org.openwms.parent` 28.1)

- Erbt von `org.sonatype.oss:oss-parent:9`; Java 25, Spring Boot 4.1.0, Spring Framework 7.0.8.
- Alle Versionen als Properties, Kommentare wie „Keep in sync with boot“ an Plugins, die Boot ebenfalls verwaltet.
- `maven-enforcer-plugin`: Maven ≥ 3.8.5, JDK = `java.version`, `DependencyConvergence`.
- Surefire führt Architekturtests aus einer Abhängigkeit aus (`dependenciesToScan` =
  `org.openwms.core.test.arch`, Includes `**/*Test.java`, `**/*Rules.java`); Failsafe für `*IT`/`*Documentation`.
- Profile für Coverage (JaCoCo, Sonar), Release (GPG, Javadoc mit UML-Doclet, Central Publishing), Site/Asciidoctor,
  OpenAPI, SchemaSpy.
- Weitere Plugins: AspectJ, git-commit-id, Jib, versions-maven-plugin.

### Dependency Management

Verwaltet u. a. `ameba-lib` (Interface21-Bibliothek), ArchUnit 1.4.1, QueryDSL, MapStruct, Feign, Logback/Loki,
Logstash-Encoder, springdoc-openapi 3.x. Die Services binden zusätzlich Spring Cloud ein (Config Client, Eureka,
Bus AMQP, OpenFeign, Resilience4j) sowie Spring Data Envers und Micrometer/OpenTelemetry.

### Projekt- und Paketstruktur

- Ein Repository je fachlicher Komponente; Service-Repository = Spring-Boot-Starter, Bibliothek `*.lib` = Fachlogik.
- Paketkonvention am Beispiel `org.openwms.common.transport`: Root-Paket mit Service-Interfaces, Entitäten und
  Controllern; `api` (View Objects `*VO`, Feign-Clients, Nachrichten), `spi` (Erweiterungspunkte wie
  `TransportUnitMoveApproval`), `impl` (Repositories, Service-Implementierungen), `events` (Event-Propagatoren),
  `commands` (Command-Listener).
- `org.openwms.core.preferences.lib` nutzt zusätzlich einen Persistenz-Port (`PreferencePersistencePort`) mit
  Adaptern für JPA, MongoDB und Dateien.

### API und SPI, Erweiterungsmechanismen

- API: REST-Controller plus Feign-Interfaces im `api`-Paket als Client-Vertrag; VOs statt Entitäten.
- SPI: funktionale Interfaces (z. B. `TransportUnitMoveApproval`, `...StateChangeApproval`), die Projekte als Spring
  Beans bereitstellen; Default-Implementierungen in `spi`.
- Aktivierung über Spring-Profile (`AMQP`, `ASYNCHRONOUS`, `DISTRIBUTED`, `INMEM` ...) und `@ConditionalOn...`.

### Architekturtests (`org.openwms.core.test.arch`)

`GlobalRules` (Zyklenfreiheit, `api` ↛ `impl`, Logger-Definition, Typnamen ohne Ziffern, kein `I`-Präfix),
`SpringRules` (eingeschränkte Sichtbarkeit von Beans, keine Feldinjektion, Namensregel für Konfigurationen),
`PresentationRules` (keine `DTO`-Namen in `api`), `OnionArchitectureRules`, Persistenzregeln. Sie hängen von
`org.ameba` ab (`@Public`, `@TxService`).

### Konfigurationsverwaltung

`bootstrap.yml` mit Spring Cloud Config Client und Eureka, Profile `DISTRIBUTED`/`OTLP`; Zugangsdaten mit
Standardwerten in der Konfiguration (z. B. `user`/`sa`). Das Konfigurations-Repository ist nicht öffentlich.

### Event Handling und Service-Kommunikation

- Fachereignisse als Spring Application Events; `*EventPropagator` leitet sie mit
  `@TransactionalEventListener` an RabbitMQ-Topic-Exchanges weiter (Routing Keys wie `tu.event.created`).
- Eingehende Befehle über `@RabbitListener` (Command-Listener).
- Synchrone Kommunikation per OpenFeign über Eureka.

### Fehlerbehandlung

Eigene Ausnahmehierarchie (`ameba`/`core.util`: `NotFoundException`, `BehaviorAwareException` mit HTTP-Status und
Message Key). `AbstractWebController` übersetzt Ausnahmen in eine proprietäre `Response`-Struktur mit übersetzten
Meldungen.

### Build-Prozesse

Maven Wrapper, GitHub Actions, Snapshot-Deployment nach Sonatype Central, Sonar/JaCoCo, Docker-Images per Jib bzw.
Dockerfile. Datenbankschemata werden über Hibernate (`ddl-auto: create/update`) erzeugt, nicht über Migrationen.

### Lizenzbedingungen

Alle analysierten Repositories stehen unter der **Apache License 2.0**. Weiterverwendung und Änderung sind erlaubt,
wenn die Lizenz beigelegt wird, Copyright-Hinweise erhalten bleiben und geänderte Dateien gekennzeichnet werden.
Abhängigkeiten wie `ameba-lib` werden nicht übernommen.

## 3. Entscheidungen je Komponente

| OpenWMS-Bestandteil | Entscheidung | Umsetzung in OpenPlatform |
|---|---|---|
| Parent-POM: zentrale Versionen, Enforcer, Surefire mit `dependenciesToScan` | **angepasst** | `org.openplatform.parent`: Import der Spring-Boot-BOM statt einzelner Versionen; Enforcer zusätzlich mit `requirePluginVersions` und `banDuplicatePomDependencyVersions`; `project.build.outputTimestamp` für reproduzierbare Builds; ohne `oss-parent` |
| Parent-POM: Release-, Site-, Sonar-, SchemaSpy-, Jib-, AspectJ-Profile | **weggelassen** | Kein Nutzen für 0.1; Veröffentlichung ist nicht freigegeben |
| `DependencyConvergence` | **weggelassen** | Camunda-SDK und Spring Boot bringen bewusst Jackson 2 und 3 mit; die Regel würde ohne Mehrwert scheitern |
| Repository je Komponente, Starter + `*.lib` | **angepasst** | Ein Repository, Maven-Module je Komponente (modularer Monolith, ADR-0002) |
| Paketkonvention Root/`api`/`spi`/`impl`/`events` | **übernommen** | in allen Fachmodulen |
| ArchUnit-Regeln (`GlobalRules`, `SpringRules`, `PresentationRules`) | **angepasst** | `org.openplatform.core.test.arch`, ohne `ameba`; neue `ModuleRules` (Camunda-Isolation, KI-Isolation, `impl`-Kapselung) |
| `OnionArchitectureRules`, Persistenzregeln | **weggelassen** | Pakete `adapter`/`domain`/`application` werden nicht verwendet |
| `core.util` (Ausnahmen, Events, AOP, Envers, Zeit, Werte) | **neu implementiert** (Teilmenge) | Nur `OpenPlatformException`, `NotFoundException`, `ConflictException`, `Hashing` und ein RFC-9457-Handler |
| `AbstractWebController` mit proprietärer `Response` | **neu implementiert** | `OpenPlatformExceptionHandler` mit Spring `ProblemDetail` und `errorCode` |
| Event-Propagator (`@TransactionalEventListener` → RabbitMQ) | **übernommen** (Muster) | `AmqpWorkItemEventPropagator` mit sprachneutraler Typ-ID |
| SPI-Erweiterungspunkte als Spring Beans | **übernommen** (Muster) | `ProcessStartPublisher`, `SpecificationGenerator` |
| Spring Cloud Config, Eureka, Gateway, Feign, Bus | **weggelassen** | Ein Prozess benötigt keine Service Discovery; `configuration`/`gateway` sind nicht verfügbar |
| Konfiguration mit Standard-Zugangsdaten | **neu implementiert** | Umgebungsvariablen, `.env` mit Zufallswerten (`scripts/init-env.sh`) |
| Schemaerzeugung durch Hibernate | **neu implementiert** | Flyway-Migrationen, Hibernate nur `validate` |
| Profile als Schalter (`AMQP`, `ASYNCHRONOUS`) | **angepasst** | Explizite Properties (`openplatform.work-items.events.amqp.enabled`) |
| `ameba-lib`, QueryDSL, MapStruct, Envers, Loki, Jolokia | **weggelassen** | Für 0.1 nicht erforderlich; weniger Abhängigkeiten |
| BPMN-Engines (Activiti/Flowable/Camunda 7) | **ersetzt** | Camunda 8 (ADR-0005) |
| Fachliche Lagerlogik (Locations, Transport Units, Preferences) | **weggelassen** | Keine Abhängigkeit zur Lagerlogistik |

## 4. Übernommener Code und Urheberhinweise

Abgeleitet (mit Original-Copyright und Änderungsvermerk im Dateikopf) sind:

- `org.openplatform.core.test.arch`: `ArchConstants`, `GlobalRules`, `SpringRules`, `PresentationRules`
- Struktur und Konventionen von `org.openplatform.parent/pom.xml` (Hinweis im POM-Kommentar)

Alle übrigen Dateien sind neu geschrieben. Siehe `NOTICE` und `THIRD_PARTY.md`.
