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
 * Signals that a model profile is not configured.
 */
public class UnknownModelProfileException extends IllegalArgumentException {

    public UnknownModelProfileException(String profile) {
        super("No model profile [%s] configured (openplatform.ai.models.profiles)".formatted(profile));
    }
}
