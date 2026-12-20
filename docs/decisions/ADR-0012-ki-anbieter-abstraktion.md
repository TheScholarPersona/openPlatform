# ADR-0012: KI-Anbieterabstraktion mit Spring AI

- Status: Akzeptiert
- Datum: 2026-12-20

## Kontext

Version 0.2 bindet den ersten echten KI-Agenten ein. Die Architekturprinzipien verlangen austauschbare KI-Anbieter
und Herstellerunabhängigkeit; als Kandidaten nennt der Auftrag Spring AI und LangChain4j. Kompatibilität mit
Spring Boot 4.1 ist Voraussetzung (ADR-0003). Geprüft am 20.12.2026 anhand der POMs auf Maven Central:

| Kandidat | Version | Ergebnis |
|---|---|---|
| Spring AI 2.1.1 | aktuell | gebaut gegen Spring Boot 4.2.1 / Spring Framework 7.1, **nicht** kompatibel mit Boot 4.1 |
| Spring AI 2.0.4 | Patch-Linie 2.0 | gebaut gegen **Spring Boot 4.1.4** und Spring Framework 7.0.12, Jackson 3.1.9 – identisch mit unserem Stack |
| LangChain4j 1.25.0 | aktuell | Kernbibliothek frameworkunabhängig; Spring-Boot-Starter nur als `1.25.0-beta35` |

## Entscheidung

- **Spring AI 2.0.4** (BOM im Parent-POM) mit den Anbieterbibliotheken `spring-ai-openai` (offizielles
  `openai-java`-SDK) und `spring-ai-anthropic` (offizielles `anthropic-java`-SDK).
- Die **Spring-AI-Starter (Autokonfiguration) werden nicht verwendet.** Das Modul `ai.models` erzeugt die
  `ChatModel`-Instanzen selbst aus eigener Konfiguration und übergibt Basis-URL, API-Key, Modell, Timeout und Retries
  explizit. So greifen die SDKs nicht unbemerkt auf Umgebungsvariablen wie `OPENAI_API_KEY` zurück, und ohne
  KI-Konfiguration wird kein Anbieter initialisiert.
- Eigene, schlanke API `org.openplatform.ai.models.LanguageModels` (`ModelRequest` → `ModelResponse` mit Text,
  Token-Verbrauch und Kosten). Kein anderes Modul sieht Spring-AI- oder SDK-Typen. Erzwungen durch die ArchUnit-Regel
  `onlyModelModuleUsesProviderSdks`.
- **Modellprofile** (`openplatform.ai.models.profiles.<name>`): Anbieter, Modell, Basis-URL, API-Key (nur aus der
  Umgebung), Temperatur, Retries, Request-Timeout und **Preise pro Million Tokens**. Unterstützte Anbieter:
  - `openai`: OpenAI sowie jeder Server mit OpenAI-kompatibler Chat-Completions-API (vLLM, Ollama, LM Studio u. a.),
    damit auch lokale, kostenfreie Modelle;
  - `anthropic`: Anthropic Messages API.
- Jeder Aufruf läuft auf einem virtuellen Thread und ist zusätzlich zum SDK-Timeout hart begrenzt. Fehler des Anbieters
  (Netzwerk, Timeout, Rate-Limit, 5xx, Authentifizierung) werden zu `ModelUnavailableException`, also zu einem
  technischen Fehler. Meldet ein Anbieter keinen Token-Verbrauch, wird er konservativ geschätzt (4 Zeichen pro Token)
  und als geschätzt markiert.

## Konsequenzen

- Ein Anbieterwechsel ist eine Konfigurationsänderung. Ein neuer Anbieter wird ausschließlich in `ai.models` ergänzt.
- Spring AI 2.1 und neuer setzen Spring Boot 4.2 voraus. Ein Upgrade erfolgt gemeinsam mit Spring Boot und Camunda
  (ADR-0003).
- Die Adapter werden ohne Netzwerk und ohne Kosten gegen einen lokalen Fake-Server getestet (`ProviderAdapterTest`,
  `AiSpecificationProcessIT`). Ein Test mit einem echten Anbieter erfordert einen API-Key und verursacht Kosten; er ist
  nicht Teil des automatischen Builds.
- Neue transitive Abhängigkeiten (u. a. OkHttp, Kotlin-Standardbibliothek, Jackson 2 für die SDKs), siehe
  `THIRD_PARTY.md`.
