# ADR-0001: Architekturentscheidungen als ADR dokumentieren

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

OpenPlatform soll nachvollziehbare Entscheidungen treffen und später teilweise von KI-Agenten weiterentwickelt werden.
Agenten und Menschen brauchen eine verlässliche, versionierte Quelle dafür, warum etwas so gebaut ist.

## Entscheidung

Wesentliche Entscheidungen werden als Markdown-ADR in `docs/decisions/` abgelegt (Kontext, Entscheidung,
Konsequenzen, Status). Projektregeln stehen ausschließlich in `AGENTS.md`; `CLAUDE.md` bindet `AGENTS.md` nur ein.

## Konsequenzen

- Entscheidungen sind im Git-Verlauf nachvollziehbar und können in Reviews referenziert werden.
- Es gibt eine einzige Quelle für Agentenanweisungen, Widersprüche zwischen `AGENTS.md` und `CLAUDE.md` sind
  ausgeschlossen.
