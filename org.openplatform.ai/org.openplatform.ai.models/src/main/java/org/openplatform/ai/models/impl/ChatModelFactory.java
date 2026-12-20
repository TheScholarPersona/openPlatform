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

import org.springframework.ai.anthropic.AnthropicChatModel;
import org.springframework.ai.anthropic.AnthropicChatOptions;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.prompt.ChatOptions;
import org.springframework.ai.openai.OpenAiChatModel;
import org.springframework.ai.openai.OpenAiChatOptions;

/**
 * Creates the Spring AI chat models from the profile configuration. All connection settings are passed explicitly;
 * the provider SDKs would otherwise fall back to environment variables such as {@code OPENAI_API_KEY}.
 */
final class ChatModelFactory {

    /** Placeholder for local OpenAI compatible servers that do not require an API key. Not a credential. */
    static final String NO_API_KEY = "not-required";

    private ChatModelFactory() {
    }

    static ChatModel create(String name, ModelsProperties.Profile profile) {
        return switch (profile.provider()) {
            case OPENAI -> OpenAiChatModel.builder().options(openAiOptions(profile, null)).build();
            case ANTHROPIC -> {
                if (isBlank(profile.apiKey())) {
                    throw new IllegalStateException("Model profile [%s]: provider anthropic requires an api-key".formatted(name));
                }
                yield AnthropicChatModel.builder().options(anthropicOptions(profile, null)).build();
            }
        };
    }

    /**
     * Options of a single request. They repeat the connection settings, so that the request does not depend on how
     * a provider merges default and request options.
     */
    static ChatOptions requestOptions(ModelsProperties.Profile profile, int maxOutputTokens) {
        return switch (profile.provider()) {
            case OPENAI -> openAiOptions(profile, maxOutputTokens);
            case ANTHROPIC -> anthropicOptions(profile, maxOutputTokens);
        };
    }

    private static OpenAiChatOptions openAiOptions(ModelsProperties.Profile profile, Integer maxOutputTokens) {
        var builder = OpenAiChatOptions.builder()
                .model(profile.model())
                .apiKey(isBlank(profile.apiKey()) ? NO_API_KEY : profile.apiKey())
                .timeout(profile.requestTimeout())
                .maxRetries(profile.maxRetries());
        if (!isBlank(profile.baseUrl())) {
            builder.baseUrl(profile.baseUrl());
        }
        if (profile.temperature() != null) {
            builder.temperature(profile.temperature());
        }
        if (maxOutputTokens != null) {
            builder.maxTokens(maxOutputTokens);
        }
        return builder.build();
    }

    private static AnthropicChatOptions anthropicOptions(ModelsProperties.Profile profile, Integer maxOutputTokens) {
        var builder = AnthropicChatOptions.builder()
                .model(profile.model())
                .apiKey(profile.apiKey())
                .timeout(profile.requestTimeout())
                .maxRetries(profile.maxRetries());
        if (!isBlank(profile.baseUrl())) {
            builder.baseUrl(profile.baseUrl());
        }
        if (profile.temperature() != null) {
            builder.temperature(profile.temperature());
        }
        if (maxOutputTokens != null) {
            builder.maxTokens(maxOutputTokens);
        }
        return builder.build();
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
