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

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Objects;

/**
 * Prices of a model, used to calculate and limit the cost of requests. The prices are configured per model profile
 * because they depend on the provider contract.
 *
 * @param inputPerMillionTokens Price per one million input tokens
 * @param outputPerMillionTokens Price per one million output tokens
 * @param currency Currency code, e.g. {@code USD}
 */
public record ModelPricing(BigDecimal inputPerMillionTokens, BigDecimal outputPerMillionTokens, String currency) {

    private static final BigDecimal MILLION = BigDecimal.valueOf(1_000_000);
    private static final int SCALE = 6;

    public ModelPricing {
        inputPerMillionTokens = inputPerMillionTokens == null ? BigDecimal.ZERO : inputPerMillionTokens;
        outputPerMillionTokens = outputPerMillionTokens == null ? BigDecimal.ZERO : outputPerMillionTokens;
        Objects.requireNonNull(currency, "currency");
        if (inputPerMillionTokens.signum() < 0 || outputPerMillionTokens.signum() < 0) {
            throw new IllegalArgumentException("Prices must not be negative");
        }
    }

    /**
     * @return {@literal true} if no prices are configured (e.g. a local model)
     */
    public boolean isFree() {
        return inputPerMillionTokens.signum() == 0 && outputPerMillionTokens.signum() == 0;
    }

    /**
     * Calculate the cost of a usage.
     *
     * @param inputTokens Input tokens
     * @param outputTokens Output tokens
     * @return The cost in {@link #currency()}
     */
    public BigDecimal cost(long inputTokens, long outputTokens) {
        return inputPerMillionTokens.multiply(BigDecimal.valueOf(inputTokens))
                .add(outputPerMillionTokens.multiply(BigDecimal.valueOf(outputTokens)))
                .divide(MILLION, SCALE, RoundingMode.UP);
    }

    /**
     * Calculate the cost of a usage.
     *
     * @param usage The usage
     * @return The cost in {@link #currency()}
     */
    public BigDecimal cost(TokenUsage usage) {
        return cost(usage.inputTokens(), usage.outputTokens());
    }
}
