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
package org.openplatform.factory.requirements;

/**
 * Public API of the requirements module.
 */
public interface SpecificationService {

    /**
     * Generate a specification with the configured {@link org.openplatform.factory.requirements.spi.SpecificationGenerator}.
     *
     * @param request The request
     * @return The specification
     * @throws SpecificationGenerationException If the generator failed or returned an unusable result
     */
    Specification generate(SpecificationRequest request);

    /**
     * Validate a specification against the original request. The validation is independent of the generator.
     *
     * @param request The original request
     * @param specification The specification to validate
     * @return The validation report
     */
    ValidationReport validate(SpecificationRequest request, Specification specification);
}
