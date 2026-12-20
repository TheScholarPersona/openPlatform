# Architektur von OpenPlatform 0.2

## Ziel und Umfang

Version 0.1 schafft die technische Basis der Software Factory: eine lokal lauffähige, modular aufgebaute Anwendung, in
der ein Entwicklungsauftrag (WorkItem) von einem Camunda-8-Prozess entgegengenommen, verarbeitet, geprüft und
abgeschlossen wird.

Version 0.2 ergänzt den ersten echten KI-Agenten: Der Agent „Business Analyst“ erzeugt die Spezifikation über ein
austauschbares Sprachmodell (ADR-0012, ADR-0013). Der deterministische Generator bleibt Standard und Rückfallebene;
der Agent wird über das Spring-Profil `ai` aktiviert. Jedes KI-Ergebnis wird unabhängig validiert und muss immer
manuell freigegeben werden.

## Systemkontext

```mermaid
flowchart LR
    Client["Client / später Factory-Portal"] -- "REST /api/v1/work-items" --> App
    subgraph Docker Compose
        App["OpenPlatform<br/>Spring Boot 4.1, Java 25"]
        PG[("PostgreSQL 17<br/>DB openplatform + DB camunda")]
        Camunda["Camunda 8.10<br/>Zeebe, Operate, Tasklist"]
        MQ["RabbitMQ 4.2"]
    end
    App -- "JPA / Flyway" --> PG
    App -- "Nachrichten, Jobs (REST/gRPC)" --> Camunda
    Camunda -- "Secondary Storage (RDBMS)" --> PG
    App -- "Status-Events" --> MQ
    Reviewer["Reviewer"] -- "Tasklist" --> Camunda
    App -. "nur Profil ai: HTTPS" .-> LLM["Sprachmodell<br/>OpenAI-kompatibel oder Anthropic"]
```

## Modulstruktur

Die Zielstruktur aus dem Entwicklungsauftrag wird schrittweise aufgebaut. Es existieren nur Module, die ein konkreter
Anwendungsfall benötigt (ADR-0002); in 0.2 kamen `ai.models` und `ai.agents` hinzu:

| Modul | Zweck | Abhängigkeiten |
|---|---|---|
| `org.openplatform.parent` | Zentrales Dependency- und Plugin-Management, Enforcer-Regeln | Spring Boot BOM, Camunda |
| `org.openplatform.core.util` | Ausnahmetypen, RFC-9457-Fehlerbehandlung, Hilfsfunktionen | Spring Web (optional) |
| `org.openplatform.core.test.arch` | Gemeinsame ArchUnit-Regeln, laufen in jedem Modul | ArchUnit |
| `org.openplatform.common.workitems` | Geschäftsobjekt WorkItem: REST-API, Persistenz, Idempotenz, Outbox, Events | core.util |
| `org.openplatform.ai.models` | Anbieterneutraler Zugriff auf Sprachmodelle, Token- und Kostenerfassung (Spring AI nur hier) | Spring AI, OpenAI-/Anthropic-SDK |
| `org.openplatform.ai.agents` | Agentenprofile, kontrollierte Agentenlaufzeit (Kosten-/Zeitlimit, Ausgabeformat) | ai.models, core.util |
| `org.openplatform.factory.requirements` | Spezifikation erzeugen (SPI, deterministisch oder Agent „Business Analyst“) und unabhängig validieren | core.util, ai.agents |
| `org.openplatform.camunda.integration` | BPMN/DMN/Formular, Job Worker, Prozessstart-Adapter | workitems, requirements, Camunda SDK |
| `org.openplatform.app` | Ausführbare Spring-Boot-Anwendung, Konfiguration, Ende-zu-Ende-Tests | alle Module |

Abhängigkeitsrichtung (zyklenfrei, durch ArchUnit geprüft):

```mermaid
flowchart BT
    util[core.util]
    workitems[common.workitems] --> util
    models[ai.models]
    agents[ai.agents] --> models
    agents --> util
    requirements[factory.requirements] --> util
    requirements --> agents
    camunda[camunda.integration] --> workitems
    camunda --> requirements
    app[app] --> camunda
```

`factory.requirements` kennt weder WorkItems noch Camunda, und die `ai`-Module kennen weder Fachmodule noch die
Orchestrierung (ArchUnit). Dadurch kann ein Generator oder KI-Agent keine Zustände verändern oder Prüfungen umgehen. `common.workitems` kennt Camunda nicht, sondern definiert den
Erweiterungspunkt `ProcessStartPublisher` (SPI), den das Camunda-Modul implementiert.

### Paketkonvention je Modul (von OpenWMS übernommen)

| Paket | Inhalt |
|---|---|
| `org.openplatform.<bereich>.<modul>` | Öffentliche Modul-API: Service-Interface, Entität, Werttypen, Ausnahmen, REST-Controller |
| `...api` | Client-Vertrag: View Objects (`*VO`) |
| `...spi` | Erweiterungspunkte, die andere Module implementieren |
| `...events` | Domänenereignisse und ihre Weiterleitung |
| `...impl` | Interne Implementierung (nicht `public`, nicht von außen nutzbar) |

## Geschäftsprozess „Work Item Processing“

Modell: `org.openplatform.camunda/org.openplatform.camunda.integration/src/main/resources/processes/work-item-processing.bpmn`

```mermaid
flowchart LR
    S((WorkItem<br/>submitted)) --> A[Start processing]
    A --> G[Generate specification]
    G --> V[Validate specification]
    V --> E[/Evaluate result<br/>DMN/]
    E --> X{Review<br/>required?}
    X -- nein --> M{ }
    X -- REVIEW --> R[Review specification<br/>User Task]
    R --> M
    R -. Timer abgelaufen .-> M
    M --> P[Store result] --> End((processed))
    A -. BPMN-Fehler: Duplikat .-> D((discarded))
    G -. BPMN-Fehler .-> F[Mark as failed] --> FE((failed))
```

| Schritt aus dem Auftrag | Umsetzung |
|---|---|
| 1. Auftrag anlegen | `POST /api/v1/work-items` (`WorkItemController`) |
| 2. Auftrag persistent speichern | `WorkItemServiceImpl.create` speichert WorkItem und den ausstehenden Prozessstart in einer Transaktion |
| 3. Camunda-Prozess starten | `ProcessStartDispatcher` (Outbox) → `CamundaProcessStartPublisher` veröffentlicht die Startnachricht |
| 4. Spezifikation erzeugen | Service Task `openplatform.specification.generate` → `SpecificationService.generate` → SPI `SpecificationGenerator` |
| 5. Spezifikation validieren | Service Task `openplatform.specification.validate` → unabhängiger `RuleBasedSpecificationValidator` |
| 6. Ergebnis bewerten | Business Rule Task, DMN `openplatform-specification-evaluation` (`APPROVED`, `REJECTED`, `REVIEW`); bei `REVIEW` User Task mit Timer |
| 7. Ergebnis speichern | Service Task `openplatform.work-item.store-result` → `WorkItemOutcomePolicy` + `WorkItemService.finish` |
| 8. Prozess abschließen | End Event `EndEvent_Processed` |

### Statusmodell

```mermaid
stateDiagram-v2
    [*] --> ACCEPTED: POST
    ACCEPTED --> PROCESSING: Start processing
    ACCEPTED --> FAILED: Start nach max. Versuchen fehlgeschlagen
    PROCESSING --> COMPLETED: APPROVED oder Review genehmigt
    PROCESSING --> REJECTED: REJECTED, Review abgelehnt oder Timeout
    PROCESSING --> FAILED: BPMN-Fehler bei der Erzeugung
```

Die Übergänge sind in `WorkItemStatus.canTransitionTo` festgelegt; die Entität erlaubt nur diese Übergänge.

### Bewertung (DMN, Hit Policy FIRST)

| Fehler | Abdeckung der Kriterien | Warnungen | Entscheidung |
|---|---|---|---|
| > 0 | – | – | REJECTED |
| – | < 1 | – | REJECTED |
| – | – | – | REVIEW, wenn `specification.provenance.kind = "AI"` (ab 0.2) |
| – | – | > 0 | REVIEW |
| – | – | – | APPROVED |

Die Fachregel, wie aus Entscheidung und Review der Endstatus wird, liegt bewusst in Java
(`WorkItemOutcomePolicy`), nicht im Worker und nicht im BPMN.

## Zuverlässigkeit

### Ausfall zwischen Datenbanktransaktion und Prozessstart (ADR-0007)

1. WorkItem und „Start ausstehend“ (`start_published_at IS NULL`) werden in **einer** Transaktion gespeichert.
2. Nach dem Commit wird der Start sofort asynchron veröffentlicht. Ein Poller (`@Scheduled`, `FOR UPDATE SKIP LOCKED`)
   veröffentlicht alle offenen Starts erneut, z. B. nach einem Absturz oder während Camunda nicht erreichbar ist.
   Fehlversuche werden mit exponentiellem Backoff wiederholt; nach `max-attempts` wird das WorkItem `FAILED`.
3. Doppelte Veröffentlichungen sind unschädlich:
   - Die WorkItem-ID ist **Message-ID**: Camunda verwirft innerhalb der TTL eine zweite Nachricht mit derselben ID.
   - Die WorkItem-ID ist **Correlation Key**: Für ein Message Start Event erzeugt Camunda höchstens eine aktive
     Instanz je Schlüssel.
   - Der erste Service Task bindet das WorkItem an genau eine Prozessinstanz. Jede weitere Instanz endet über den
     BPMN-Fehler `WORK_ITEM_NOT_PROCESSABLE` ohne Seiteneffekte.

### Idempotenz

| Stelle | Mechanismus |
|---|---|
| `POST /api/v1/work-items` | Optionaler Header `Idempotency-Key` (eindeutiger DB-Index + SHA-256 des Inhalts). Wiederholung → `200` mit `Idempotent-Replayed: true`; anderer Inhalt → `409 IDEMPOTENCY_KEY_REUSED`. Parallele Anfragen werden über die Unique-Constraint aufgelöst. |
| Start processing | Gleiche Prozessinstanz → keine Änderung; andere Instanz oder Endzustand → BPMN-Fehler |
| Generate/Validate | Frei von Seiteneffekten. Validierung und deterministischer Generator sind deterministisch; der KI-Agent kann bei erneuter Zustellung ein anderes Ergebnis liefern (und kostet erneut), gespeichert wird nur das Ergebnis der gebundenen Instanz |
| Store result / Mark failed | Gleiche Instanz und gleicher Endstatus → keine Änderung; sonst BPMN-Fehler (Incident) |
| Datenbank | Optimistisches Locking (`@Version`) |

### Fehlerbehandlung

| Fehlerart | Behandlung |
|---|---|
| Fachlicher Fehler im Worker (z. B. Generator liefert kein Ergebnis) | `CamundaError.bpmnError(...)` → Error Boundary Event im Modell |
| Technischer Fehler im Worker (DB, Netzwerk) | Exception → Job wird mit Backoff (5 s) erneut zugestellt (3–5 Versuche je Task), danach Incident in Operate |
| Camunda beim Start nicht erreichbar | Outbox-Retry mit exponentiellem Backoff, danach `FAILED` |
| REST-Fehler | RFC 9457 Problem Details mit `errorCode` (`OpenPlatformExceptionHandler`), Validierungsfehler `400` |
| KI-Agent: Kosten-/Zeitlimit, ungültige Ausgabe | fachlicher Fehler `SPECIFICATION_GENERATION_FAILED` → `FAILED` mit Grund und bisherigen Kosten |
| KI-Anbieter nicht erreichbar | technischer Fehler → 3 Retries, danach Incident |
| Review nicht rechtzeitig | Timer-Boundary-Event (`openplatform.camunda.review-timeout`, Standard 72 h) → `REJECTED` |

### Prozessversionierung

Das Prozessmodell trägt einen `versionTag` (`0.2.0`; 0.2 propagiert den Fehlergrund vom Error-Boundary-Event). Beim Start der Anwendung werden BPMN, DMN und Formular über
`@Deployment` bereitgestellt; Camunda legt nur bei geänderten Inhalten eine neue Version an. Laufende Instanzen bleiben
auf ihrer Version, neue Nachrichten starten die jeweils neueste Version.

## Events

Statusänderungen werden als `WorkItemStatusChangedEvent` veröffentlicht und nach dem Commit an die Topic-Exchange
`openplatform.work-items` gesendet (Routing Key `work-item.status-changed.<status>`, Typ-ID
`openplatform.work-item.status-changed`). In 0.1 ist die Zustellung *at-most-once* (Benachrichtigung); kein
Geschäftszustand hängt davon ab (ADR-0010).

## KI-Architektur (ab 0.2)

```mermaid
flowchart LR
    W["Worker<br/>generate"] --> S["SpecificationService"]
    S --> G{"Generator<br/>(Konfiguration)"}
    G -- deterministic --> D["DeterministicSpecificationGenerator"]
    G -- business-analyst --> BA["BusinessAnalystSpecificationGenerator"]
    BA --> R["AgentRunner<br/>Kosten-/Zeitlimit, JSON-Ausgabe"]
    R --> M["LanguageModels<br/>Modellprofil, Preise"]
    M --> P["Spring AI: OpenAI-kompatibel / Anthropic"]
    W2["Worker<br/>validate"] --> V["RuleBasedSpecificationValidator<br/>(unabhängig)"]
    V --> DMN["DMN: KI-Ergebnis → REVIEW"]
```

| Agenteneigenschaft | Umsetzung 0.2 |
|---|---|
| Rolle, Version | Agentenprofil (`openplatform.ai.agents.profiles.<id>`) |
| Arbeitsanweisung, Ein-/Ausgabeformat | Datei im Klassenpfad, z. B. `agents/business-analyst.md`; Eingabe als JSON in `<input>`-Tags, Ausgabe genau ein JSON-Objekt |
| Modell | Modellprofil (`openplatform.ai.models.profiles.<name>`): Anbieter, Modell, Basis-URL, API-Key aus der Umgebung, Preise |
| Fähigkeiten | beschreibend im Profil |
| Werkzeuge, Berechtigungen | keine Werkzeuge (Profil mit Werkzeugen wird abgelehnt); kein Zugriff auf Plattformzustand (ArchUnit) |
| Kontext | nur der Auftrag (kein Gedächtnis, kein Wissensspeicher) |
| Kostenlimit | Prüfung des ungünstigsten Falls vor jedem Modellaufruf |
| Zeitlimit | für den ganzen Lauf; Job-Timeout des Workers 10 min |

Jeder Agentenlauf wird mit Agent, Version, Anbieter, Modell, Versuchen, Tokens, Kosten und Dauer als
`specification.provenance` gespeichert und ist über `GET /api/v1/work-items/{id}` abrufbar.

## Sicherheit

- Keine Zugangsdaten im Repository; `scripts/init-env.sh` erzeugt zufällige Passwörter in `.env`.
- Alle Ports sind in Docker Compose nur an `127.0.0.1` gebunden.
- API-Keys für Sprachmodelle kommen ausschließlich aus Umgebungsvariablen (`OPENPLATFORM_AI_API_KEY`), die SDKs
  lesen keine weiteren Umgebungsvariablen. Ohne Profil `ai` wird kein Anbieter kontaktiert.
- Die Inhalte von Aufträgen werden im Profil `ai` an den konfigurierten Modellanbieter übertragen. Für vertrauliche
  Inhalte ist ein lokales Modell (OpenAI-kompatibler Server) zu verwenden.
- Bekannte Einschränkung (seit 0.1): Die REST-API der Anwendung und die Camunda-API sind lokal **nicht authentifiziert**.
  Keycloak/OIDC ist für eine spätere Version geplant (siehe `docs/roadmap.md`).
