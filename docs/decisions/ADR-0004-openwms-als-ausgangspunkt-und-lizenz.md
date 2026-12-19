# ADR-0004: OpenWMS als Ausgangspunkt, Lizenz Apache 2.0

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

OpenWMS.org dient als technischer und architektonischer Ausgangspunkt. Alle verfügbaren Repositories stehen unter
Apache 2.0. Fachliche Lagerlogik soll nicht übernommen werden.

## Entscheidung

- Übernommen bzw. angepasst werden Build-Konventionen (Parent-POM), Paketkonvention (`api`/`spi`/`impl`/`events`),
  die gemeinsamen ArchUnit-Regeln und das Muster der Event-Propagatoren. Die Entscheidung je Komponente steht in
  `docs/openwms-baseline.md`.
- Nicht übernommen werden Spring Cloud (Eureka, Config, Bus, Feign), `ameba-lib`, QueryDSL, MapStruct, Envers sowie
  jede Lagerlogik.
- OpenPlatform wird unter der **Apache License 2.0** lizenziert. Damit ist die Weiterverwendung des OpenWMS-Codes
  ohne Lizenzkonflikt möglich; abgeleitete Dateien behalten den Original-Copyright-Hinweis und erhalten einen
  Änderungsvermerk. `NOTICE` und `THIRD_PARTY.md` nennen die Herkunft.

## Konsequenzen

- Keine Abhängigkeit zu OpenWMS-Artefakten zur Laufzeit; OpenPlatform ist eigenständig baubar.
- Wird die Projektlizenz später geändert, sind die abgeleiteten Dateien weiterhin nach Apache 2.0 zu behandeln.
