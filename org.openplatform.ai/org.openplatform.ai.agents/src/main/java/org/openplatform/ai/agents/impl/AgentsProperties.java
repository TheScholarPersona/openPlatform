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
package org.openplatform.ai.agents.impl;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Positive;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;
import org.springframework.validation.annotation.Validated;

import java.math.BigDecimal;
import java.time.Duration;
import java.util.List;
import java.util.Map;

/**
 * Configuration of the agent profiles.
 *
 * @param profiles Agent profiles by id
 */
@Validated
@ConfigurationProperties(prefix = "openplatform.ai.agents")
record AgentsProperties(Map<String, @Valid Profile> profiles) {

    AgentsProperties {
        profiles = profiles == null ? Map.of() : Map.copyOf(profiles);
    }

    /**
     * An agent profile.
     *
     * @param role Role of the agent
     * @param version Version of the profile
     * @param instructions Location of the work instructions, e.g. {@code classpath:agents/business-analyst.md}
     * @param modelProfile Model profile to use
     * @param capabilities Capabilities (descriptive)
     * @param tools Tools of the agent. Not supported yet, must be empty
     * @param costLimit Cost limit per run in the currency of the model profile (optional)
     * @param timeLimit Time limit per run
     * @param maxOutputTokens Maximum output tokens per model request
     * @param maxAttempts Maximum model requests per run
     */
    record Profile(@NotBlank String role,
                   @NotBlank String version,
                   @NotBlank String instructions,
                   @NotBlank String modelProfile,
                   List<String> capabilities,
                   List<String> tools,
                   BigDecimal costLimit,
                   @DefaultValue("120s") Duration timeLimit,
                   @DefaultValue("4000") @Positive int maxOutputTokens,
                   @DefaultValue("2") @Positive int maxAttempts) {
    }
}
