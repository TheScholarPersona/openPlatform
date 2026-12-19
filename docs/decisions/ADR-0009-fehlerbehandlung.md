# ADR-0009: Fehlerbehandlung

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

Fehler müssen nachvollziehbar sein und dürfen weder Aufträge verlieren noch Prozesse unbemerkt hängen lassen.

## Entscheidung

| Ebene | Regel |
|---|---|
| Fachliche Ausnahmen | Hierarchie `OpenPlatformException` mit stabilem `errorCode` (`NotFoundException`, `ConflictException`, ...) |
| REST | RFC 9457 Problem Details (`OpenPlatformExceptionHandler`, `spring.mvc.problemdetails.enabled`), `404`, `409`, `400` für Validierungsfehler |
| Worker: fachlicher Fehler | BPMN-Fehler (`CamundaError.bpmnError`) mit Fehlercode und ggf. Variablen; im Modell durch Error Boundary Events behandelt (z. B. `SPECIFICATION_GENERATION_FAILED` → `Mark as failed`) |
| Worker: technischer Fehler | Exception weiterwerfen → Job-Retry mit Backoff, nach Ausschöpfung Incident in Operate (manuell lösbar) |
| Worker: Inkonsistenz | BPMN-Fehler ohne Boundary Event → Incident (bewusst sichtbar) |
| Prozessstart | Outbox-Retry, letzter Fehler in `process.lastStartError` sichtbar, nach `max-attempts` `FAILED` |
| Logging | Englische Meldungen mit IDs in eckigen Klammern, keine sensiblen Daten |

## Konsequenzen

- Jeder Fehler ist entweder im WorkItem (Status, `failureReason`, `lastStartError`) oder in Operate (Incident)
  sichtbar.
- Incidents erfordern einen Betriebsprozess (Monitoring/Alerting ab 0.5).
