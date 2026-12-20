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
import java.time.Duration;

/**
 * Response of a language model.
 *
 * @param text Generated text, never {@literal null}
 * @param profile Name of the used profile
 * @param provider Provider
 * @param model Model that answered (as reported by the provider, otherwise the configured one)
 * @param usage Token usage
 * @param cost Cost of the request, calculated with the profile pricing
 * @param currency Currency of the cost
 * @param duration Duration of the request
 */
public record ModelResponse(String text, String profile, String provider, String model, TokenUsage usage,
                            BigDecimal cost, String currency, Duration duration) {

    public ModelResponse {
        text = text == null ? "" : text;
    }
}
