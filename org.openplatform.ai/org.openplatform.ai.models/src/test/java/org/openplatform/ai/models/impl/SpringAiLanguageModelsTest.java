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
import org.junit.jupiter.api.Test;
import org.openplatform.ai.models.ModelRequest;
import org.openplatform.ai.models.ModelUnavailableException;
import org.openplatform.ai.models.UnknownModelProfileException;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.metadata.ChatResponseMetadata;
import org.springframework.ai.chat.metadata.DefaultUsage;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.model.ChatResponse;
import org.springframework.ai.chat.model.Generation;
import org.springframework.ai.chat.prompt.Prompt;

import java.math.BigDecimal;
import java.time.Clock;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class SpringAiLanguageModelsTest {

    private SpringAiLanguageModels models;

    @AfterEach
    void close() {
        if (models != null) {
            models.close();
        }
    }

    private static ModelsProperties.Profile profile(Duration requestTimeout) {
        return new ModelsProperties.Profile(ModelsProperties.Provider.OPENAI, "test-model", "http://localhost:1/v1",
                null, null, 0, requestTimeout,
                new ModelsProperties.Pricing(new BigDecimal("1.00"), new BigDecimal("2.00"), "USD"));
    }

    private SpringAiLanguageModels modelsWith(ChatModel chatModel, Duration requestTimeout) {
        models = new SpringAiLanguageModels(new ModelsProperties(Map.of("default", profile(requestTimeout))),
                (name, profile) -> chatModel, Clock.systemUTC());
        return models;
    }

    private static ModelRequest request(Duration timeout) {
        return new ModelRequest("default", "You are a test.", "Say hello", 100, timeout);
    }

    private static ChatResponse response(String text, Integer in, Integer out, String model) {
        var metadata = ChatResponseMetadata.builder().model(model).usage(new DefaultUsage(in, out)).build();
        return new ChatResponse(List.of(new Generation(new AssistantMessage(text))), metadata);
    }

    @Test
    void shouldReturnTextUsageAndCost() {
        var chatModel = mock(ChatModel.class);
        var prompt = new AtomicReference<Prompt>();
        when(chatModel.call(any(Prompt.class))).thenAnswer(i -> {
            prompt.set(i.getArgument(0));
            return response("Hello", 1_000, 500, "test-model-2026");
        });

        var response = modelsWith(chatModel, Duration.ofSeconds(10)).call(request(Duration.ofSeconds(5)));

        assertThat(response.text()).isEqualTo("Hello");
        assertThat(response.model()).isEqualTo("test-model-2026");
        assertThat(response.provider()).isEqualTo("openai");
        assertThat(response.usage().inputTokens()).isEqualTo(1_000);
        assertThat(response.usage().outputTokens()).isEqualTo(500);
        assertThat(response.usage().estimated()).isFalse();
        assertThat(response.cost()).isEqualByComparingTo("0.002");
        assertThat(response.currency()).isEqualTo("USD");
        assertThat(prompt.get().getSystemMessage().getText()).isEqualTo("You are a test.");
        assertThat(prompt.get().getUserMessage().getText()).isEqualTo("Say hello");
        assertThat(prompt.get().getOptions().getMaxTokens()).isEqualTo(100);
        assertThat(prompt.get().getOptions().getModel()).isEqualTo("test-model");
    }

    @Test
    void shouldEstimateUsageWhenProviderReportsNone() {
        var chatModel = mock(ChatModel.class);
        when(chatModel.call(any(Prompt.class))).thenReturn(response("12345678", null, null, null));

        var response = modelsWith(chatModel, Duration.ofSeconds(10)).call(request(Duration.ofSeconds(5)));

        assertThat(response.usage().estimated()).isTrue();
        assertThat(response.usage().outputTokens()).isEqualTo(2);
        assertThat(response.usage().inputTokens()).isPositive();
        assertThat(response.model()).isEqualTo("test-model");
    }

    @Test
    void shouldTimeOut() {
        var chatModel = mock(ChatModel.class);
        when(chatModel.call(any(Prompt.class))).thenAnswer(i -> {
            Thread.sleep(5_000);
            return response("late", 1, 1, null);
        });
        var languageModels = modelsWith(chatModel, Duration.ofSeconds(10));

        assertThatThrownBy(() -> languageModels.call(request(Duration.ofMillis(200))))
                .isInstanceOf(ModelUnavailableException.class)
                .hasMessageContaining("did not answer within");
    }

    @Test
    void shouldLimitTimeoutToProfileTimeout() {
        var chatModel = mock(ChatModel.class);
        when(chatModel.call(any(Prompt.class))).thenAnswer(i -> {
            Thread.sleep(5_000);
            return response("late", 1, 1, null);
        });
        var languageModels = modelsWith(chatModel, Duration.ofMillis(200));

        assertThatThrownBy(() -> languageModels.call(request(Duration.ofMinutes(5))))
                .isInstanceOf(ModelUnavailableException.class)
                .hasMessageContaining("PT0.2S");
    }

    @Test
    void shouldTranslateProviderFailures() {
        var chatModel = mock(ChatModel.class);
        when(chatModel.call(any(Prompt.class))).thenThrow(new IllegalStateException("HTTP 503"));
        var languageModels = modelsWith(chatModel, Duration.ofSeconds(10));

        assertThatThrownBy(() -> languageModels.call(request(Duration.ofSeconds(5))))
                .isInstanceOf(ModelUnavailableException.class)
                .hasMessageContaining("HTTP 503");
    }

    @Test
    void shouldRejectUnknownProfiles() {
        var languageModels = modelsWith(mock(ChatModel.class), Duration.ofSeconds(10));

        assertThat(languageModels.profileNames()).containsExactly("default");
        assertThatThrownBy(() -> languageModels.profile("other")).isInstanceOf(UnknownModelProfileException.class);
        assertThatThrownBy(() -> languageModels.call(new ModelRequest("other", "s", "u", 1, Duration.ofSeconds(1))))
                .isInstanceOf(UnknownModelProfileException.class);
    }
}
