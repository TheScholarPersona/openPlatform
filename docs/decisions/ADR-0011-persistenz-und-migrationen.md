# ADR-0011: Persistenz mit PostgreSQL, JPA und Flyway

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

OpenWMS erzeugt Schemata mit Hibernate (`ddl-auto: create/update`). Für reproduzierbare Deployments und Neustarts ohne
Datenverlust werden versionierte Migrationen benötigt.

## Entscheidung

- PostgreSQL 17; eine Datenbank `openplatform` für die Anwendung und eine Datenbank `camunda` für Camundas Secondary
  Storage in derselben Instanz, jeweils mit eigenem Benutzer.
- Schemaänderungen ausschließlich mit Flyway (`classpath:db/migration`, Dateinamen `V<n>__<modul>_<beschreibung>.sql`,
  global eindeutige Versionen). Hibernate validiert das Schema beim Start (`ddl-auto: validate`).
- JPA/Hibernate für Entitäten; Spezifikation und Validierungsbericht werden in 0.1 als `jsonb` am WorkItem
  gespeichert, Akzeptanzkriterien relational (`work_item_acceptance_criterion`).

## Konsequenzen

- Ein Schema, das nicht zu den Entitäten passt, verhindert den Start (wurde während der Entwicklung bereits
  erkannt: `CHAR(64)` vs. `VARCHAR(64)`).
- Sobald `Specification` und `Evaluation` eigenständig verwendet werden, werden sie eigene Tabellen.
