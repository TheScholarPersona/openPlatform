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
package org.openplatform.factory.requirements.spi;

import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.SpecificationRequest;

/**
 * Extension point for specification generators. Implementations: a deterministic, template based generator
 * ({@code deterministic}) and the AI agent "Business Analyst" ({@code business-analyst}), see ADR-0006 and ADR-0013.
 * <p>
 * Contract:
 * <ul>
 *     <li>Implementations are free of side effects with respect to OpenPlatform state (no persistence, no workflow
 *     access). They receive the request and return a specification.</li>
 *     <li>The result is always validated by an independent validator; a generator cannot mark its own result as
 *     valid.</li>
 *     <li>Implementations should be deterministic for the same input or document their non-determinism, because a
 *     job may be executed more than once.</li>
 *     <li>A business failure is signalled with
 *     {@link org.openplatform.factory.requirements.SpecificationGenerationException}, a technical failure (e.g. a
 *     timeout of a model provider) with any other runtime exception, which leads to a retry.</li>
 * </ul>
 */
public interface SpecificationGenerator {

    /**
     * @return Unique name of the generator, used for selection by configuration
     * ({@code openplatform.factory.requirements.generator})
     */
    String name();

    /**
     * @return Version of the generator, stored with every generated specification
     */
    String version();

    /**
     * Generate a specification.
     *
     * @param request The request
     * @return The specification, never {@literal null}
     */
    Specification generate(SpecificationRequest request);
}
