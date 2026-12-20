# Installation und lokaler Betrieb

Diese Anleitung wurde am 19.12.2026 auf Ubuntu 24.04 (x86_64, 4 CPU, 16 GB RAM) vollständig ausgeführt
(siehe `docs/reports/test-report-0.1.md`).

## Voraussetzungen

| Werkzeug | Version | Prüfen |
|---|---|---|
| JDK | 25 (getestet: Eclipse Temurin 25.0.5.1+2) | `java -version` |
| Docker Engine mit Compose v2 | getestet: Docker 29.9, Compose 5.7 | `docker compose version` |
| curl, jq, openssl | beliebig aktuell | für Smoke-Test und `init-env.sh` |
| Freier Arbeitsspeicher | ≥ 4 GB | Camunda ist auf 2 GB begrenzt |

Maven muss nicht installiert sein: Der Maven Wrapper (`./mvnw`) lädt Maven 3.9.16 und prüft die SHA-256-Summe.
Freie Ports auf `127.0.0.1`: 8080 (OpenPlatform), 5432, 5672, 15672, 26500, 8088, 9600 (alle in `.env` änderbar).

## Schnellstart (automatisiert)

```bash
export JAVA_HOME=/pfad/zu/jdk-25
./scripts/smoke-test.sh --keep-running
```

Das Skript erzeugt `.env`, baut das Projekt, startet alle Container, führt einen Auftrag durch den Prozess, prüft
Persistenz, Idempotenz und einen Neustart und schreibt einen Bericht nach `smoke-results/`.

## Schritt für Schritt

```bash
# 1. Lokale Umgebung mit zufälligen Passwörtern erzeugen (einmalig, .env wird nie überschrieben)
./scripts/init-env.sh

# 2. Bauen (ohne Tests, schnell) – das Jar liegt danach in org.openplatform.app/target/openplatform.jar
./mvnw -DskipTests package

# 3. Infrastruktur und Anwendung starten und warten, bis alle Healthchecks grün sind
docker compose up -d --build --wait

# 4. Status prüfen
docker compose ps
curl -s localhost:8080/actuator/health | jq .status
```

## Ersten Auftrag anlegen

```bash
curl -s -X POST localhost:8080/api/v1/work-items \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-1' \
  -d '{
        "title": "Projektwebsite erstellen",
        "description": "Erstelle eine Website mit Kontaktformular.",
        "acceptanceCriteria": [
          "Die Startseite ist erreichbar.",
          "Das Kontaktformular prüft Pflichtfelder."
        ]
      }' | jq .

# Status abfragen (ID aus der Antwort einsetzen)
curl -s localhost:8080/api/v1/work-items/<id> | jq '{status, result: .result.decision}'
```

Nach etwa einer Sekunde ist der Status `COMPLETED` mit `decision = APPROVED`. Ein Auftrag mit unscharfen
Kriterien (z. B. „Die Seite lädt schnell.“) bleibt im Status `PROCESSING`, bis die Review-Aufgabe in Tasklist erledigt
oder der Timer abgelaufen ist.

## Oberflächen

| Oberfläche | URL | Anmeldung |
|---|---|---|
| OpenPlatform Health | http://localhost:8080/actuator/health | – |
| Camunda Operate (Prozessinstanzen, Incidents) | http://localhost:8088/operate | `CAMUNDA_ADMIN_USERNAME` / `CAMUNDA_ADMIN_PASSWORD` aus `.env` |
| Camunda Tasklist (Review-Aufgaben) | http://localhost:8088/tasklist | wie oben |
| RabbitMQ Management | http://localhost:15672 | `RABBITMQ_USERNAME` / `RABBITMQ_PASSWORD` aus `.env` |

## Stoppen, Neustart, Zurücksetzen

```bash
docker compose stop          # anhalten, Daten bleiben erhalten
docker compose up -d --wait  # wieder starten
docker compose down          # Container entfernen, Volumes (Daten) bleiben erhalten
docker compose down -v       # alles inkl. Daten löschen; danach ggf. auch .env löschen
```

Wichtig: Die Passwörter in `.env` werden beim ersten Start in die Volumes übernommen. Wer `.env` löscht, muss auch
die Volumes löschen (`docker compose down -v`).

## Anwendung außerhalb von Docker starten

```bash
docker compose up -d --wait postgres rabbitmq camunda
set -a; source .env; set +a
export OPENPLATFORM_DB_URL=jdbc:postgresql://localhost:${POSTGRES_HOST_PORT}/${OPENPLATFORM_DB_NAME}
export OPENPLATFORM_RABBITMQ_USERNAME=$RABBITMQ_USERNAME OPENPLATFORM_RABBITMQ_PASSWORD=$RABBITMQ_PASSWORD
java -jar org.openplatform.app/target/openplatform.jar
```

## Konfiguration (Umgebungsvariablen)

| Variable | Standard | Bedeutung |
|---|---|---|
| `OPENPLATFORM_DB_URL` | `jdbc:postgresql://localhost:5432/openplatform` | JDBC-URL |
| `OPENPLATFORM_DB_USERNAME` / `OPENPLATFORM_DB_PASSWORD` | `openplatform` / – (Pflicht) | Datenbankzugang |
| `OPENPLATFORM_RABBITMQ_HOST`, `..._PORT`, `..._USERNAME`, `..._PASSWORD` | `localhost`, `5672`, `openplatform`, – | RabbitMQ |
| `OPENPLATFORM_EVENTS_AMQP_ENABLED` | `true` | Events an RabbitMQ senden |
| `CAMUNDA_GRPC_ADDRESS` / `CAMUNDA_REST_ADDRESS` | `http://localhost:26500` / `http://localhost:8088` | Camunda-Endpunkte |
| `CAMUNDA_AUTH_METHOD` (+ `CAMUNDA_AUTH_USERNAME/PASSWORD`) | `none` | `none`, `basic` oder `oidc` |
| `OPENPLATFORM_REVIEW_TIMEOUT` | `PT72H` | Frist für die manuelle Prüfung |
| `OPENPLATFORM_SPECIFICATION_GENERATOR` | `deterministic` | Name des Spezifikationsgenerators (ohne Profil `ai`) |

## KI-Agent „Business Analyst“ aktivieren (optional, ab 0.2)

Standardmäßig erzeugt OpenPlatform Spezifikationen deterministisch, ohne Sprachmodell und ohne Kosten. Den KI-Agenten
schaltet das Spring-Profil `ai` ein. **Ein kommerzieller Anbieter verursacht Kosten**; den API-Key und den Vertrag
stellen Sie selbst bereit. Der Inhalt der Aufträge wird an den Anbieter übertragen.

In `.env` eintragen (die Datei wird nie eingecheckt):

```bash
OPENPLATFORM_SPRING_PROFILES=ai
OPENPLATFORM_AI_PROVIDER=openai            # openai (auch OpenAI-kompatible Server) oder anthropic
OPENPLATFORM_AI_MODEL=<Modellname des Anbieters>
OPENPLATFORM_AI_API_KEY=<Ihr API-Key>
OPENPLATFORM_AI_PRICE_INPUT_PER_MILLION_TOKENS=<Preis laut Vertrag>
OPENPLATFORM_AI_PRICE_OUTPUT_PER_MILLION_TOKENS=<Preis laut Vertrag>
OPENPLATFORM_AI_BUSINESS_ANALYST_COST_LIMIT=0.50   # pro Auftrag, in OPENPLATFORM_AI_CURRENCY
```

Danach `docker compose up -d --wait openplatform`. Im Log erscheinen beim Start die Zeilen `Model profile [default]
configured` und `Agent [business-analyst] ... configured`.

Lokales Modell ohne Kosten, z. B. Ollama auf dem Host:

```bash
OPENPLATFORM_SPRING_PROFILES=ai
OPENPLATFORM_AI_PROVIDER=openai
OPENPLATFORM_AI_BASE_URL=http://host.docker.internal:11434/v1
OPENPLATFORM_AI_MODEL=<lokales Modell>
OPENPLATFORM_AI_API_KEY=
```

| Variable | Standard | Bedeutung |
|---|---|---|
| `OPENPLATFORM_SPRING_PROFILES` | leer | `ai` aktiviert den Agenten |
| `OPENPLATFORM_AI_PROVIDER` | `openai` | `openai` oder `anthropic` |
| `OPENPLATFORM_AI_MODEL` | – (Pflicht im Profil `ai`) | Modellname beim Anbieter |
| `OPENPLATFORM_AI_BASE_URL` | Anbieter-Standard | Basis-URL, bei `openai` inklusive `/v1` |
| `OPENPLATFORM_AI_API_KEY` | leer | API-Key (bei `anthropic` Pflicht) |
| `OPENPLATFORM_AI_PRICE_INPUT_PER_MILLION_TOKENS` / `..._OUTPUT_...` | `0` | Preise; ohne Preise wirkt das Kostenlimit nicht (Warnung im Log) |
| `OPENPLATFORM_AI_CURRENCY` | `USD` | Währung der Preise und des Kostenlimits |
| `OPENPLATFORM_AI_BUSINESS_ANALYST_COST_LIMIT` | `0.50` | maximale Kosten je Auftrag |
| `OPENPLATFORM_AI_BUSINESS_ANALYST_TIME_LIMIT` | `180s` | maximale Dauer je Auftrag (unter 10 min) |

Verhalten: Jede KI-Spezifikation landet nach der Validierung in der **manuellen Prüfung** (Tasklist). Kosten, Modell und
Token-Verbrauch stehen im WorkItem unter `result.specification.provenance`. Wird ein Limit erreicht oder liefert das
Modell kein gültiges Ergebnis, endet der Auftrag mit `FAILED` und Grund. Ist der Anbieter nicht erreichbar, entsteht
nach drei Versuchen ein Incident in Operate, den man nach Behebung dort fortsetzen kann.

## Fehlerbehebung

| Symptom | Ursache / Lösung |
|---|---|
| `JDK 25 is required` beim Build | `JAVA_HOME` auf ein JDK 25 setzen |
| `run ./scripts/init-env.sh` bei `docker compose up` | `.env` fehlt |
| `password authentication failed` | `.env` wurde nach dem ersten Start geändert; `docker compose down -v` |
| Port belegt | Port in `.env` ändern (z. B. `POSTGRES_HOST_PORT=15432`) |
| WorkItem bleibt `ACCEPTED` | Camunda nicht erreichbar; `process.lastStartError` in der API-Antwort und `docker compose logs camunda` prüfen. Der Start wird automatisch wiederholt. |
| WorkItem bleibt `PROCESSING` | Review offen (Tasklist) oder Incident (Operate) |
| Start bricht mit `openplatform.ai.models.profiles.default.model` ab | Profil `ai` aktiv, aber `OPENPLATFORM_AI_MODEL` fehlt |
| Incident am Task *Generate specification* | Modellanbieter nicht erreichbar, API-Key falsch oder Rate-Limit; Fehlermeldung in Operate |
