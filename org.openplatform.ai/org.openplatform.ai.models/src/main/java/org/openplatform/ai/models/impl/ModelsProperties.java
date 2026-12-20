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

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PositiveOrZero;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;
import org.springframework.validation.annotation.Validated;

import java.math.BigDecimal;
import java.time.Duration;
import java.util.Map;

/**
 * Configuration of the language model profiles. API keys are read from the environment and never stored in
 * versioned files.
 *
 * @param profiles Model profiles by name
 */
@Validated
@ConfigurationProperties(prefix = "openplatform.ai.models")
record ModelsProperties(Map<String, @Valid Profile> profiles) {

    ModelsProperties {
        profiles = profiles == null ? Map.of() : Map.copyOf(profiles);
    }

    /**
     * A model profile.
     *
     * @param provider Provider
     * @param model Model name at the provider
     * @param baseUrl Base URL of the API (optional, provider default otherwise). For {@code openai} it includes the
     * version path, e.g. {@code http://localhost:11434/v1} for a local OpenAI compatible server
     * @param apiKey API key (optional for local OpenAI compatible servers)
     * @param temperature Sampling temperature (optional)
     * @param maxRetries Retries of the provider client for transient errors (rate limits, server errors)
     * @param requestTimeout Upper bound for a single request
     * @param pricing Prices for cost accounting
     */
    record Profile(@NotNull Provider provider,
                   @NotBlank String model,
                   String baseUrl,
                   String apiKey,
                   Double temperature,
                   @DefaultValue("2") @PositiveOrZero int maxRetries,
                   @DefaultValue("120s") Duration requestTimeout,
                   @DefaultValue @Valid Pricing pricing) {
    }

    /**
     * Prices of a model.
     *
     * @param inputPerMillionTokens Price per one million input tokens
     * @param outputPerMillionTokens Price per one million output tokens
     * @param currency Currency
     */
    record Pricing(@DefaultValue("0") @PositiveOrZero BigDecimal inputPerMillionTokens,
                   @DefaultValue("0") @PositiveOrZero BigDecimal outputPerMillionTokens,
                   @DefaultValue("USD") @NotBlank String currency) {
    }

    /**
     * Supported providers. {@code OPENAI} covers every server with an OpenAI compatible chat completions API (e.g.
     * vLLM, Ollama, LM Studio).
     */
    enum Provider {
        OPENAI, ANTHROPIC;

        String id() {
            return name().toLowerCase(java.util.Locale.ROOT);
        }
    }
}
