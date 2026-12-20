# ADR-0013: Kontrollierte Agentenlaufzeit und Agent „Business Analyst“

- Status: Akzeptiert
- Datum: 2026-12-20
- Ergänzt: ADR-0006

## Kontext

Der erste Agent soll Aufträge analysieren und Spezifikationen erzeugen (Roadmap 0.2). Langfristig hat jeder Agent
Rolle, Arbeitsanweisung, Modell, Fähigkeiten, Werkzeuge, Berechtigungen, Kontext, Kosten- und Zeitlimit sowie ein
Ein- und Ausgabeformat. Agenten dürfen ihre Berechtigungen oder Qualitätskontrollen nicht selbst außer Kraft setzen.
Sprachmodelle sind nicht deterministisch, können falsch formatierte oder inhaltlich falsche Ergebnisse liefern und
sind über die Eingabe manipulierbar (Prompt Injection).

## Entscheidung

**Agentenprofile** (`openplatform.ai.agents.profiles.<id>`, Modul `ai.agents`) sind versionierte Plattform-
Konfiguration: Rolle, Version, Arbeitsanweisung (Datei im Klassenpfad, enthält das Ausgabeformat), Modellprofil,
Fähigkeiten, Kostenlimit, Zeitlimit, maximale Ausgabe-Tokens und maximale Versuche. Profile werden beim Start
validiert; ein fehlerhaftes Profil verhindert den Start. **Werkzeuge werden in 0.2 nicht unterstützt**, ein Profil mit
Werkzeugen wird abgelehnt. Berechtigungen ergeben sich damit vollständig aus der Architektur.

**Agentenlaufzeit** (`AgentRunner`):

| Kontrolle | Umsetzung |
|---|---|
| Kostenlimit | Vor jedem Modellaufruf wird der ungünstigste Fall (geschätzte Eingabe + maximale Ausgabe) gegen das Restbudget geprüft. Ein Aufruf, der das Limit überschreiten könnte, wird nicht gesendet (`AGENT_LIMIT_EXCEEDED`) |
| Zeitlimit | gilt für den ganzen Lauf inklusive aller Versuche; jeder Modellaufruf erhält nur die Restzeit |
| Ausgabeformat | genau ein JSON-Objekt des erwarteten Typs; ein ungültiges Ergebnis wird mit Fehlerhinweis einmal zur Korrektur zurückgegeben (`max-attempts`), danach `AGENT_OUTPUT_INVALID` |
| Prompt Injection | Die Eingabe wird als Daten in `<input>`-Tags übergeben (Tags in der Eingabe werden entschärft). Plattformregeln werden jeder Arbeitsanweisung angehängt. Wirksamer Schutz entsteht aber erst durch die folgenden Punkte |
| Kein Zugriff | Das Modul `ai` hängt weder von Fachmodulen noch von der Orchestrierung ab (ArchUnit `aiModulesAreIndependentOfBusinessAndOrchestration`). Ein Agent liefert nur einen Vorschlag |
| Nachvollziehbarkeit | Jeder Lauf erzeugt einen Ausführungsdatensatz (Agent, Version, Anbieter, Modell, Versuche, Tokens, Kosten, Dauer). Er wird als `provenance` mit der Spezifikation gespeichert |

**Business Analyst** (`BusinessAnalystSpecificationGenerator`, Generator `business-analyst`) implementiert das SPI
`SpecificationGenerator`. Er übergibt den Auftrag als JSON und bildet das Ergebnis auf `Specification` ab. Die Referenz
stammt immer aus dem Auftrag, nie vom Agenten. Aktivierung über das Spring-Profil `ai`, sonst bleibt der deterministische
Generator aktiv.

**Unabhängige Prüfung und Freigabe:**

1. Der regelbasierte Validator (jetzt `rule-based-v2`) prüft das Ergebnis gegen den ursprünglichen Auftrag, zusätzlich
   die Struktur: eindeutige IDs, keine leeren Anforderungen, jeder Abnahmetest prüft mindestens eine Anforderung.
2. Die DMN-Tabelle hat die neue Eingabe `specification.provenance.kind` und die Regel **„KI-generierte
   Spezifikationen erfordern immer eine manuelle Prüfung“** (`REVIEW`). Fehler und fehlende Abdeckung führen weiterhin
   zu `REJECTED`. Ein KI-Ergebnis kann so nicht ohne menschliche Freigabe abgeschlossen werden. Die Regel liegt
   außerhalb jeder Agentenreichweite.

**Fehlerabbildung:** Limit überschritten oder ungültige Ausgabe ergeben einen fachlichen Fehler
(`SPECIFICATION_GENERATION_FAILED` → BPMN-Fehler → WorkItem `FAILED` mit Grund und Kosten). Anbieter nicht verfügbar ist
ein technischer Fehler: 3 Job-Retries, danach ein Incident in Operate. Der Job-Timeout des Generierungs-Workers beträgt
10 Minuten und liegt damit über dem Zeitlimit des Agenten (Standard 180 s). Höchstens 4 Generierungen laufen je
Instanz parallel.

## Konsequenzen

- Eine erneute Zustellung des Jobs führt zu einem neuen Modellaufruf. Das kostet erneut und kann ein anderes Ergebnis
  liefern. Gespeichert wird nur das Ergebnis der gebundenen Prozessinstanz (ADR-0007/0008).
- Kostenlimits wirken nur, wenn im Modellprofil Preise konfiguriert sind (Warnung beim Start). Ein globales Budget
  (pro Tag oder Projekt) und eigene Geschäftsobjekte `Execution` und `CostRecord` folgen später.
- Die Plattformregel zur manuellen Prüfung kann bei nachgewiesener Qualität (Evaluationsdatensatz) gelockert werden,
  aber nur durch eine Änderung der DMN mit Review, nie durch einen Agenten.
- Behobener Fehler aus 0.1: Die Variablen eines BPMN-Fehlers sind lokal zum Boundary-Event. Der Fehlergrund wird jetzt
  per Output-Mapping an den Prozess übergeben (Prozess-`versionTag` 0.2.0).
