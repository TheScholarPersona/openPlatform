# ADR-0002: Modularer Monolith statt Microservices

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

OpenWMS verteilt jede Komponente auf einen eigenen Service mit Eureka, Config Server und Gateway. Der Auftrag
verlangt, mit einer modularen Anwendung zu beginnen und Microservices erst bei nachgewiesenem Nutzen einzuführen.
Die Repositories `org.openwms.configuration` und `org.openwms.gateway` sind nicht öffentlich verfügbar.

## Entscheidung

- Eine Spring-Boot-Anwendung (`org.openplatform.app`) bündelt alle Module in einem Prozess.
- Module sind eigenständige Maven-Artefakte mit klaren APIs (Root-Paket, `api`, `spi`) und interner Implementierung
  (`impl`). Die Grenzen werden durch ArchUnit geprüft (Zyklenfreiheit, `impl`-Kapselung, Abhängigkeitsrichtung).
- Es werden nur Module angelegt, die ein konkreter Anwendungsfall braucht. In 0.1: `core.util`, `core.test.arch`,
  `common.workitems`, `factory.requirements`, `camunda.integration`, `app`.
- Abweichung von der Zielstruktur: Das Modul für das Geschäftsobjekt WorkItem heißt `common.workitems` (statt
  `common.tasks`), weil „Task“ in Camunda bereits belegt ist (Service/User Task). Die Camunda-Unterbereiche
  `workers`, `processes`, `decisions` sind vorerst Pakete bzw. Ressourcenordner in `camunda.integration`.

## Konsequenzen

- Kein Netzwerk zwischen Modulen, einfache Transaktionen, ein Deployment, geringer Betriebsaufwand.
- Ein späteres Herauslösen bleibt möglich: Module kommunizieren über Interfaces und Events, Datenbanktabellen sind
  einem Modul zugeordnet.
- Kriterien für einen eigenen Service (künftiges ADR): unterschiedliche Skalierung (z. B. KI-Worker), unabhängige
  Release-Zyklen, Isolation von Fehlern oder Berechtigungen.
