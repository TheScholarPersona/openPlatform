# ADR-0006: Kontrollierte KI-Integration über SPI und unabhängige Prüfung

- Status: Akzeptiert
- Datum: 2026-12-19
- Ergänzt durch: ADR-0012, ADR-0013 (Umsetzung des ersten Agenten in 0.2)

## Kontext

Version 0.1 erzeugt Spezifikationen deterministisch. Später sollen austauschbare KI-Agenten diese Aufgabe übernehmen.
Agenten dürfen ihre Berechtigungen oder Qualitätskontrollen nicht selbst außer Kraft setzen; Ergebnisse sollen
unabhängig geprüft werden.

## Entscheidung

- Erweiterungspunkt `org.openplatform.factory.requirements.spi.SpecificationGenerator` (`name`, `version`,
  `generate`). Referenzimplementierung: `DeterministicSpecificationGenerator`. Auswahl per Konfiguration
  (`openplatform.factory.requirements.generator`), unbekannte Namen führen zu einem Startfehler.
- Die Validierung (`RuleBasedSpecificationValidator`) ist vom Generator unabhängig und prüft die Spezifikation gegen den
  **ursprünglichen Auftrag** (z. B. Abdeckung aller Akzeptanzkriterien). Die Entscheidung trifft die DMN-Tabelle.
- Das Modul `factory` darf nicht von `common` (WorkItems) und nicht von Camunda abhängen (ArchUnit). Ein Generator
  bekommt nur Eingabedaten und liefert ein Ergebnis; Speichern und Statusänderungen erfolgen ausschließlich durch die
  Orchestrierung.
- Agenteneigenschaften (Rolle, Arbeitsanweisung, Modell, Fähigkeiten, Werkzeuge, Berechtigungen, Kontext, Kosten- und
  Zeitlimit, Ein-/Ausgabeformat) werden erst mit dem ersten echten Agenten (0.2) modelliert, um keine ungenutzten
  Abstraktionen zu bauen.

## Konsequenzen

- Ein KI-Agent kann ohne Änderung von Prozess, Validator oder Persistenz eingebunden werden.
- Auch ein fehlerhafter oder „halluzinierender“ Generator kann kein ungeprüftes Ergebnis durchsetzen
  (Test: `RuleBasedSpecificationValidatorTest.shouldDetectUncoveredCriteriaIndependentlyOfTheGenerator`).
- Nicht-deterministische Generatoren müssen mit mehrfacher Jobzustellung umgehen (Ergebnis kann sich unterscheiden;
  gespeichert wird nur das Ergebnis der Instanz, die das WorkItem gebunden hat).
