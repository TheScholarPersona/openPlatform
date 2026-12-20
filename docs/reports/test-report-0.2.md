# Testbericht OpenPlatform 0.2 (Zwischenstand)

Datum: 20.12.2026 · Umgebung: Linux-Container, Temurin JDK 25.0.5.1+2, Maven 3.9.16 (Wrapper), Docker 29.9.3,
Compose v2. Alle Tests wurden tatsächlich ausgeführt. Kein Test ruft einen echten Modellanbieter auf.

## Zusammenfassung

| Ebene | Ausgeführt | Bestanden | Fehlgeschlagen | Nicht ausführbar |
|---|---|---|---|---|
| Unit-Tests | 88 | 88 | 0 | 0 |
| Architekturtests (16 ArchUnit-Regeln × 7 Module + 8 modulübergreifend) | 120 | 120 | 0 | 0 |
| Prozessmodelltests | 3 | 3 | 0 | 0 |
| Integrationstests (Testcontainers + Camunda Process Test) | 13 | 13 | 0 | 0 |
| Smoke-Test (Docker Compose, Ende-zu-Ende, deterministischer Generator) | 13 Prüfungen | 13 | 0 | 0 |
| Test gegen einen echten Modellanbieter | – | – | – | **nicht ausgeführt**: benötigt API-Key und Kostenfreigabe |

`./mvnw -B clean verify` im Wurzelverzeichnis: **BUILD SUCCESS** (2:39 min), 224 Testausführungen, 0 Fehler,
0 übersprungen, keine Maven- oder JVM-Warnungen.

## Neu in 0.2

| Modul | Testklasse | Tests | Prüft |
|---|---|---|---|
| `ai.models` | `ModelPricingTest` | 5 | Kostenberechnung, Aufrunden, Token-Schätzung |
| `ai.models` | `SpringAiLanguageModelsTest` | 6 | Text/Usage/Kosten, geschätzte Usage, Timeout (Anfrage und Profil), Fehlerübersetzung, unbekanntes Profil |
| `ai.models` | `ProviderAdapterTest` | 4 | **echte Spring-AI-Adapter** gegen lokalen Fake-Server: OpenAI-Format inkl. `Authorization`-Header, OpenAI-kompatibler Server ohne Key, Anthropic-Format inkl. `x-api-key`, Pflicht-Key für Anthropic |
| `ai.agents` | `DefaultAgentRunnerTest` | 9 | JSON-Ausgabe (auch in Code-Fences), Eingabe als Daten (Tag-Entschärfung), Korrekturversuch, ungültige Ausgabe, Kostenlimit vor dem Aufruf, Budget erschöpft, Zeitlimit über Versuche, technische Fehler, unbekannter Agent |
| `ai.agents` | `AgentsConfigurationTest` | 4 | Profil laden, fehlende Anweisung, unbekanntes Modellprofil, Werkzeuge abgelehnt |
| `factory.requirements` | `BusinessAnalystSpecificationGeneratorTest` | 7 | Abbildung und Herkunft/Kosten, Auftrag als JSON ohne interne ID, unvollständige Ausgabe → Validator lehnt ab, Fehlerabbildung fachlich/technisch, Arbeitsanweisung enthält Format |
| `factory.requirements` | `RuleBasedSpecificationValidatorTest` | +1 | Strukturfehler (doppelte IDs, leere Anforderung, Test ohne Anforderung) |
| `camunda.integration` | `ProcessModelTest` | +1 | Output-Mapping des Fehlergrunds am Error-Boundary-Event |
| alle | `ModuleRules` | +2 Regeln | `onlyModelModuleUsesProviderSdks`, `aiModulesAreIndependentOfBusinessAndOrchestration` |

### Integrationstest `AiSpecificationProcessIT` (Spring-Profil `ai`)

PostgreSQL (Testcontainers), Camunda 8.10.14 (Camunda Process Test) und ein lokaler Fake-Server mit
OpenAI-kompatibler API. Der Weg läuft vollständig über den echten Spring-AI-Client. Dauer 33 s.

| Test | Nachweis |
|---|---|
| `shouldGenerateSpecificationWithAgentAndRequireReview` | Agent erzeugt gültige Spezifikation → DMN `REVIEW` trotz fehlerfreier Validierung → Freigabe → `COMPLETED`; `provenance` mit Modell, Tokens (1200/300) und Kosten (0,0018 USD); Auftrag als Daten in `<input>`, Plattformregeln im System-Prompt, API-Key im Header |
| `shouldRejectAgentResultThatFailsIndependentValidation` | Agent lässt ein Akzeptanzkriterium weg → Validator erkennt es → `REJECTED` |
| `shouldFailWorkItemWhenAgentProducesNoValidOutput` | zwei ungültige Antworten (Text, abgeschnittenes JSON) → ein Korrekturversuch → `FAILED` mit Grund |
| `shouldCreateIncidentWhenProviderIsUnavailable` | Anbieter antwortet 503 → 3 Job-Versuche → Incident, WorkItem bleibt `PROCESSING` |

Der dritte Test schlug im ersten Lauf fehl: Im WorkItem stand „Processing failed“ statt des Fehlergrunds. Ursache war
ein Modellfehler aus 0.1. Die Variablen eines BPMN-Fehlers sind lokal zum Boundary-Event und erreichen den Task
*Mark as failed* nicht. Seit dem Output-Mapping im BPMN ist der Test grün; der Fall ist zusätzlich durch
`ProcessModelTest` abgesichert.

### Bestehende Tests

`WorkItemProcessIT` (9 Szenarien aus 0.1) läuft unverändert grün; das Verhalten mit dem deterministischen Generator
ist unverändert (`APPROVED` ohne Review).

## Smoke-Test (`./scripts/smoke-test.sh`)

Lauf `20261220T141951Z` mit Version 0.2.0-SNAPSHOT und der erweiterten Compose-Konfiguration: 13 bestanden,
0 fehlgeschlagen, 0 nicht ausführbar. Der Neustart erfolgte auf bestehenden Volumes aus 0.1, also inklusive
Bereitstellung der neuen Prozess- und Entscheidungsversion. Der Smoke-Test verwendet den deterministischen
Generator; der KI-Pfad ist durch `AiSpecificationProcessIT` abgedeckt.

## Bekannte Log-Meldungen

Während der Integrationstests protokolliert der Camunda-Container „Expected to handle request, but an unexpected error
occurred“ (in 0.1 und 0.2 jeweils etwa 45-mal). Die Meldungen entstehen beim Bootstrap und beim „Cluster purge“ der
Camunda-Process-Test-Laufzeit zwischen den Tests und betreffen keine Anfrage der Anwendung.

## Nicht abgedeckt

- Ein echter Modellanbieter: Qualität der Spezifikationen, reale Latenzen und Kosten. Benötigt einen API-Key und eine
  Freigabe der Kosten oder ein lokales Modell.
- Ein Evaluationsdatensatz (Regressionstests der Agentenqualität) ist noch nicht vorhanden.
- Weiterhin offen aus 0.1: Last-/Mehrinstanzbetrieb, RabbitMQ-Ausfall, Authentifizierung, Windows/macOS.
