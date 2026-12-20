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
package org.openplatform.ai.models;

import java.time.Duration;
import java.util.Objects;

/**
 * A single, stateless request to a language model.
 *
 * @param profile Name of the configured model profile ({@code openplatform.ai.models.profiles.<name>})
 * @param systemPrompt Instructions of the caller (trusted)
 * @param userPrompt Input of the request (may contain untrusted content)
 * @param maxOutputTokens Upper bound of generated tokens, bounds the cost of a request
 * @param timeout Maximum duration of the request
 */
public record ModelRequest(String profile, String systemPrompt, String userPrompt, int maxOutputTokens, Duration timeout) {

    public ModelRequest {
        Objects.requireNonNull(profile, "profile");
        Objects.requireNonNull(systemPrompt, "systemPrompt");
        Objects.requireNonNull(userPrompt, "userPrompt");
        Objects.requireNonNull(timeout, "timeout");
        if (maxOutputTokens <= 0) {
            throw new IllegalArgumentException("maxOutputTokens must be positive");
        }
        if (timeout.isNegative() || timeout.isZero()) {
            throw new IllegalArgumentException("timeout must be positive");
        }
    }
}
