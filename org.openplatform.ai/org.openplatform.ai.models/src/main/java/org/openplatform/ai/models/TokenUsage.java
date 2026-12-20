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

/**
 * Token usage of a model request.
 *
 * @param inputTokens Tokens of the prompt
 * @param outputTokens Generated tokens
 * @param estimated {@literal true} if the provider did not report the usage and it was estimated from the text length
 */
public record TokenUsage(long inputTokens, long outputTokens, boolean estimated) {

    /** Rough number of characters per token, used for estimates only. */
    public static final int CHARS_PER_TOKEN = 4;

    public TokenUsage {
        if (inputTokens < 0 || outputTokens < 0) {
            throw new IllegalArgumentException("Token counts must not be negative");
        }
    }

    /**
     * Estimate the number of tokens of a text. Intentionally rounds up, the estimate is used for budget checks.
     *
     * @param text The text
     * @return The estimated number of tokens
     */
    public static long estimateTokens(String text) {
        return text == null ? 0 : (text.length() + CHARS_PER_TOKEN - 1) / CHARS_PER_TOKEN;
    }

    /**
     * Add another usage.
     *
     * @param other The other usage
     * @return The sum
     */
    public TokenUsage plus(TokenUsage other) {
        return new TokenUsage(inputTokens + other.inputTokens, outputTokens + other.outputTokens, estimated || other.estimated);
    }

    /**
     * @return An empty usage
     */
    public static TokenUsage none() {
        return new TokenUsage(0, 0, false);
    }
}
