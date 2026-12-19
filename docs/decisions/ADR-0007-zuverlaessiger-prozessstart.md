# ADR-0007: Zuverlässiger Prozessstart mit Transactional Outbox

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

Ein Auftrag wird in PostgreSQL gespeichert, der Prozess läuft in Camunda. Eine verteilte Transaktion gibt es nicht.
Fällt die Anwendung zwischen Commit und Prozessstart aus oder ist Camunda nicht erreichbar, darf weder ein Auftrag
verloren gehen noch doppelt verarbeitet werden.

## Entscheidung

1. **Outbox in der Entität:** WorkItem und der ausstehende Start (`start_published_at IS NULL`,
   `next_start_attempt_at`, `start_attempts`, `last_start_error`) werden in einer Transaktion gespeichert. Eine eigene
   Outbox-Tabelle ist für einen einzigen Nachrichtentyp nicht nötig.
2. **Zustellung:** sofort nach dem Commit (asynchron) und zusätzlich durch einen Poller (Standard alle 5 s), der fällige
   Starts mit `FOR UPDATE SKIP LOCKED` sperrt (mehrere Instanzen möglich). Fehlversuche: exponentieller Backoff
   (2 s … 5 min), nach 20 Versuchen Status `FAILED`.
3. **Idempotenter Start in Camunda:** Start über die Nachricht `openplatform.work-item.submitted` mit
   - Message-ID = WorkItem-ID (Camunda verwirft Duplikate innerhalb der TTL von 1 h, `409`/`ALREADY_EXISTS` gilt als
     Erfolg),
   - Correlation Key = WorkItem-ID (höchstens eine aktive Instanz je Schlüssel für Message Start Events),
   - Bindung im ersten Service Task: Das WorkItem wird an genau eine Prozessinstanz gebunden, jede weitere Instanz
     endet über den BPMN-Fehler `WORK_ITEM_NOT_PROCESSABLE`.
4. Die Prozessreferenz (`process_instance_key`) speichert der erste Worker, weil die Veröffentlichung einer Nachricht
   keine Instanz-ID liefert.

## Konsequenzen

- At-least-once-Zustellung mit garantiert höchstens einer wirksamen Verarbeitung.
- Zwischen Annahme und Start können Sekunden vergehen (Status `ACCEPTED`).
- Getestet: `shouldRecoverPendingStartAfterCrashBetweenCommitAndProcessStart`,
  `shouldRetryProcessStartWhenEngineIsUnavailable`, `shouldIgnoreDuplicateProcessStarts`.
