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
 * Public description of a configured model profile. Credentials are never part of it.
 *
 * @param name Name of the profile
 * @param provider Provider, e.g. {@code openai} or {@code anthropic}
 * @param model Model name at the provider
 * @param pricing Prices
 * @param maxTimeout Upper bound for the timeout of a single request
 */
public record ModelProfile(String name, String provider, String model, ModelPricing pricing, Duration maxTimeout) {

    public ModelProfile {
        Objects.requireNonNull(name, "name");
        Objects.requireNonNull(provider, "provider");
        Objects.requireNonNull(model, "model");
        Objects.requireNonNull(pricing, "pricing");
        Objects.requireNonNull(maxTimeout, "maxTimeout");
    }
}
