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

import org.junit.jupiter.api.Test;

import java.math.BigDecimal;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class ModelPricingTest {

    @Test
    void shouldCalculateCostPerMillionTokens() {
        var pricing = new ModelPricing(new BigDecimal("3.00"), new BigDecimal("15.00"), "USD");

        assertThat(pricing.cost(1_000_000, 0)).isEqualByComparingTo("3");
        assertThat(pricing.cost(2_000, 1_000)).isEqualByComparingTo("0.021");
        assertThat(pricing.cost(new TokenUsage(1, 1, false))).isEqualByComparingTo("0.000018");
    }

    @Test
    void shouldRoundCostUp() {
        var pricing = new ModelPricing(new BigDecimal("0.10"), BigDecimal.ZERO, "USD");

        assertThat(pricing.cost(1, 0)).isEqualByComparingTo("0.000001");
    }

    @Test
    void shouldTreatMissingPricesAsFree() {
        var pricing = new ModelPricing(null, null, "EUR");

        assertThat(pricing.isFree()).isTrue();
        assertThat(pricing.cost(10_000, 10_000)).isEqualByComparingTo("0");
    }

    @Test
    void shouldRejectNegativePrices() {
        assertThatThrownBy(() -> new ModelPricing(new BigDecimal("-1"), BigDecimal.ZERO, "USD"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void shouldEstimateTokensConservatively() {
        assertThat(TokenUsage.estimateTokens(null)).isZero();
        assertThat(TokenUsage.estimateTokens("abcd")).isEqualTo(1);
        assertThat(TokenUsage.estimateTokens("abcde")).isEqualTo(2);
    }
}
