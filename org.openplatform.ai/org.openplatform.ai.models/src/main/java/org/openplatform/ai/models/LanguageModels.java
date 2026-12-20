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

import java.util.Set;

/**
 * Provider independent access to the configured language models.
 */
public interface LanguageModels {

    /**
     * @return Names of all configured profiles
     */
    Set<String> profileNames();

    /**
     * Get the description of a profile.
     *
     * @param name Name of the profile
     * @return The profile
     * @throws UnknownModelProfileException If no such profile is configured
     */
    ModelProfile profile(String name);

    /**
     * Send a request to a model. The request is executed synchronously and bounded by {@link ModelRequest#timeout()}.
     *
     * @param request The request
     * @return The response
     * @throws UnknownModelProfileException If the profile is not configured
     * @throws ModelUnavailableException If the provider could not be reached, timed out or rejected the request; this
     * is a technical failure and may be retried
     */
    ModelResponse call(ModelRequest request);
}
