/*
 * Copyright 2026 the OpenPlatform authors.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * https://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
package org.openplatform.ai.models.impl;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.openplatform.ai.models.ModelRequest;

import java.math.BigDecimal;
import java.time.Clock;
import java.time.Duration;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Tests the real Spring AI provider adapters against a local fake server: request format, authentication header,
 * parsing of text and token usage.
 */
class ProviderAdapterTest {

    private FakeProviderServer server;
    private SpringAiLanguageModels models;

    @BeforeEach
    void start() throws Exception {
        server = new FakeProviderServer();
    }

    @AfterEach
    void stop() {
        if (models != null) {
            models.close();
        }
        server.close();
    }

    private static ModelsProperties.Pricing pricing() {
        return new ModelsProperties.Pricing(new BigDecimal("1"), new BigDecimal("1"), "USD");
    }

    @Test
    void shouldCallOpenAiCompatibleApi() {
        var profile = new ModelsProperties.Profile(ModelsProperties.Provider.OPENAI, "gpt-fake", server.baseUrl() + "/v1",
                "test-key-openai", 0.2, 0, Duration.ofSeconds(10), pricing());
        models = new SpringAiLanguageModels(new ModelsProperties(Map.of("openai", profile)), ChatModelFactory::create,
                Clock.systemUTC());

        var response = models.call(new ModelRequest("openai", "System text", "User text", 321, Duration.ofSeconds(10)));

        assertThat(response.text()).isEqualTo("Hello from OpenAI");
        assertThat(response.model()).isEqualTo("gpt-fake-1");
        assertThat(response.usage().inputTokens()).isEqualTo(12);
        assertThat(response.usage().outputTokens()).isEqualTo(4);
        assertThat(response.cost()).isEqualByComparingTo("0.000016");
        assertThat(server.requests()).hasSize(1);
        var request = server.requests().getFirst();
        assertThat(request.headers().get("Authorization")).containsExactly("Bearer test-key-openai");
        assertThat(request.body()).contains("\"model\":\"gpt-fake\"", "System text", "User text", "321");
    }

    @Test
    void shouldCallOpenAiCompatibleServerWithoutApiKey() {
        var profile = new ModelsProperties.Profile(ModelsProperties.Provider.OPENAI, "local-model", server.baseUrl() + "/v1",
                null, null, 0, Duration.ofSeconds(10), pricing());
        models = new SpringAiLanguageModels(new ModelsProperties(Map.of("local", profile)), ChatModelFactory::create,
                Clock.systemUTC());

        var response = models.call(new ModelRequest("local", "s", "u", 10, Duration.ofSeconds(10)));

        assertThat(response.text()).isEqualTo("Hello from OpenAI");
    }

    @Test
    void shouldCallAnthropicApi() {
        var profile = new ModelsProperties.Profile(ModelsProperties.Provider.ANTHROPIC, "claude-fake", server.baseUrl(),
                "test-key-anthropic", null, 0, Duration.ofSeconds(10), pricing());
        models = new SpringAiLanguageModels(new ModelsProperties(Map.of("anthropic", profile)), ChatModelFactory::create,
                Clock.systemUTC());

        var response = models.call(new ModelRequest("anthropic", "System text", "User text", 222, Duration.ofSeconds(10)));

        assertThat(response.text()).isEqualTo("Hello from Anthropic");
        assertThat(response.provider()).isEqualTo("anthropic");
        assertThat(response.model()).isEqualTo("claude-fake-1");
        assertThat(response.usage().inputTokens()).isEqualTo(20);
        assertThat(response.usage().outputTokens()).isEqualTo(5);
        var request = server.requests().getFirst();
        assertThat(request.headers().get("X-api-key")).containsExactly("test-key-anthropic");
        assertThat(request.body()).contains("\"model\":\"claude-fake\"", "System text", "User text", "222");
    }

    @Test
    void shouldRequireApiKeyForAnthropic() {
        var profile = new ModelsProperties.Profile(ModelsProperties.Provider.ANTHROPIC, "claude-fake", server.baseUrl(),
                " ", null, 0, Duration.ofSeconds(10), pricing());

        assertThatThrownBy(() -> ChatModelFactory.create("anthropic", profile))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("requires an api-key");
    }
}
