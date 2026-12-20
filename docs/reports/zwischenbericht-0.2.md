# Zwischenbericht OpenPlatform 0.2

Datum: 20.12.2026 · Branch: `claude/jolly-fermat-gorcvp` · Version 0.2.0-SNAPSHOT

## Ergebnis

Der erste echte KI-Agent ist umgesetzt und durchgängig getestet. Der Agent „Business Analyst“ erzeugt Spezifikationen
über ein austauschbares Sprachmodell: OpenAI, ein OpenAI-kompatibler Server (z. B. lokal) oder Anthropic. Er läuft
mit Kosten- und Zeitlimit, und sein Ergebnis wird unabhängig validiert und immer manuell freigegeben. Ohne
Konfiguration verhält sich OpenPlatform wie 0.1 (deterministischer Generator, keine Kosten).

Version 0.2 ist damit **nicht abgeschlossen**. Offen sind die Anforderungsanalyse mit Rückfragen, ein
Evaluationsdatensatz und ein Lauf gegen einen echten Anbieter (siehe unten).

## Umsetzung

| Bereich | Ergebnis | Nachweis |
|---|---|---|
| Kompatibilität | Spring AI 2.0.4 ist gegen Spring Boot 4.1.4 gebaut; 2.1.x verlangt Boot 4.2, der LangChain4j-Starter ist Beta | ADR-0012 |
| Modellzugriff (`ai.models`) | eigene API, Modellprofile mit Preisen, OpenAI-kompatibel und Anthropic, harte Timeouts, Kostenberechnung | `ProviderAdapterTest`, `SpringAiLanguageModelsTest` |
| Agentenlaufzeit (`ai.agents`) | Profile (Rolle, Version, Anweisung, Modell, Fähigkeiten, Limits), Kostenprüfung vor jedem Aufruf, Zeitlimit, JSON-Format mit Korrekturversuch, Eingabe als Daten, keine Werkzeuge | `DefaultAgentRunnerTest`, `AgentsConfigurationTest` |
| Business Analyst | `SpecificationGenerator` mit Arbeitsanweisung `agents/business-analyst.md`; Herkunft, Tokens und Kosten in `specification.provenance` | `BusinessAnalystSpecificationGeneratorTest`, `AiSpecificationProcessIT` |
| Unabhängige Prüfung | Validator `rule-based-v2` (Strukturprüfungen), DMN-Regel `Rule_AiGenerated` → immer `REVIEW` | `AiSpecificationProcessIT` |
| Schutz vor Selbstermächtigung | ArchUnit: Anbieter-SDKs nur in `ai.models`; `ai` kennt keine Fachmodule und keine Orchestrierung; Regeln in `AGENTS.md` | `ModuleRules`, `ApplicationArchitectureTest` |
| Betrieb | Spring-Profil `ai`, Umgebungsvariablen in `.env.example` und Compose, Zugriff auf lokale Modelle über `host.docker.internal` | Smoke-Test, `docs/installation.md` |
| Fehlerbehebung aus 0.1 | Fehlergrund wird vom Error-Boundary-Event an den Prozess übergeben (`versionTag` 0.2.0) | `ProcessModelTest`, `AiSpecificationProcessIT` |

Tests: 224 Testausführungen im vollständigen Build und 13 von 13 im Smoke-Test, alle grün. Einzelheiten im
[Testbericht 0.2](test-report-0.2.md).

## Entscheidungen

- ADR-0012: KI-Anbieterabstraktion mit Spring AI 2.0.4, ohne Autokonfigurations-Starter, eigene API und Modellprofile.
- ADR-0013: Kontrollierte Agentenlaufzeit, Agent „Business Analyst“, Pflicht zur manuellen Prüfung per DMN,
  Fehlerabbildung, Job-Timeout.

## Offene Punkte und benötigte Entscheidungen

1. **Test mit einem echten Modell** (Qualität, Latenz, Kosten): Dafür braucht es entweder einen API-Key mit
   Kostenfreigabe (OpenAI oder Anthropic) oder ein lokales Modell (OpenAI-kompatibler Server). Ohne diese
   Entscheidung wird kein kostenpflichtiger Dienst verwendet.
2. **Anforderungsanalyse mit Rückfragen:** offene Fragen im Review beantworten und neu analysieren lassen
   (BPMN-Schleife mit begrenzter Anzahl Durchläufe), Formular mit Anzeige der Spezifikation.
3. **Evaluationsdatensatz** mit Beispielaufträgen und erwarteten Eigenschaften als Regressionstest für Agenten.
4. Geschäftsobjekte `Execution` und `CostRecord` mit globalem Budget.
