# ADR-0010: Statusereignisse über RabbitMQ

- Status: Akzeptiert
- Datum: 2026-12-19

## Kontext

RabbitMQ ist Teil des Stacks; OpenWMS leitet Fachereignisse nach dem Commit an Topic-Exchanges weiter. Andere
Komponenten (Portal, Monitoring) sollen Statusänderungen abonnieren können.

## Entscheidung

- Jede Statusänderung erzeugt ein `WorkItemStatusChangedEvent` (Spring Event).
- `AmqpWorkItemEventPropagator` sendet es nach dem Commit an die Topic-Exchange `openplatform.work-items` mit Routing
  Key `work-item.status-changed.<status>` als JSON. Der Header `__TypeId__` enthält die sprachneutrale Typ-ID
  `openplatform.work-item.status-changed` statt eines Java-Klassennamens.
- Abschaltbar über `openplatform.work-items.events.amqp.enabled`.
- Zustellgarantie in 0.1: *at-most-once*. Kein Geschäftszustand und kein Prozessschritt hängt von diesen Nachrichten
  ab; RabbitMQ dient nicht der Prozesssteuerung (das übernimmt Camunda).

## Konsequenzen

- Bei einem Absturz direkt nach dem Commit kann ein Ereignis fehlen. Eine transaktionale Event-Outbox ist für eine
  spätere Version vorgesehen (Roadmap).
