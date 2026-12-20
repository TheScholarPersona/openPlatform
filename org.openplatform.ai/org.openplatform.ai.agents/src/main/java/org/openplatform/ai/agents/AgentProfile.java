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
package org.openplatform.ai.agents;

import java.math.BigDecimal;
import java.time.Duration;
import java.util.List;
import java.util.Objects;

/**
 * Definition of an agent. Profiles are configuration of the platform, they are versioned with the source code and
 * cannot be changed by an agent.
 *
 * @param id Unique id, e.g. {@code business-analyst}
 * @param role Role, e.g. {@code Business Analyst}
 * @param version Version of the profile (instructions and limits); stored with every result
 * @param instructions Work instructions including the required output format (system prompt)
 * @param modelProfile Name of the model profile to use
 * @param capabilities Capabilities of the agent (descriptive)
 * @param costLimit Maximum cost of one run in the currency of the model profile, {@literal null} for no limit
 * @param timeLimit Maximum duration of one run
 * @param maxOutputTokens Maximum output tokens per model request
 * @param maxAttempts Maximum model requests per run (an invalid answer may be corrected once or more)
 */
public record AgentProfile(String id, String role, String version, String instructions, String modelProfile,
                           List<String> capabilities, BigDecimal costLimit, Duration timeLimit, int maxOutputTokens,
                           int maxAttempts) {

    public AgentProfile {
        Objects.requireNonNull(id, "id");
        Objects.requireNonNull(role, "role");
        Objects.requireNonNull(version, "version");
        Objects.requireNonNull(instructions, "instructions");
        Objects.requireNonNull(modelProfile, "modelProfile");
        Objects.requireNonNull(timeLimit, "timeLimit");
        capabilities = capabilities == null ? List.of() : List.copyOf(capabilities);
        if (instructions.isBlank()) {
            throw new IllegalArgumentException("Agent [%s] has no instructions".formatted(id));
        }
        if (costLimit != null && costLimit.signum() <= 0) {
            throw new IllegalArgumentException("Agent [%s]: costLimit must be positive".formatted(id));
        }
        if (timeLimit.isNegative() || timeLimit.isZero()) {
            throw new IllegalArgumentException("Agent [%s]: timeLimit must be positive".formatted(id));
        }
        if (maxOutputTokens <= 0 || maxAttempts <= 0) {
            throw new IllegalArgumentException("Agent [%s]: maxOutputTokens and maxAttempts must be positive".formatted(id));
        }
    }
}
