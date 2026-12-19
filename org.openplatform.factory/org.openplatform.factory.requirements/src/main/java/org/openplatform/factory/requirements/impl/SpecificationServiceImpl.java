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
package org.openplatform.factory.requirements.impl;

import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.SpecificationGenerationException;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.SpecificationService;
import org.openplatform.factory.requirements.ValidationReport;
import org.openplatform.factory.requirements.spi.SpecificationGenerator;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.List;
import java.util.stream.Collectors;

class SpecificationServiceImpl implements SpecificationService {

    private static final Logger LOGGER = LoggerFactory.getLogger(SpecificationServiceImpl.class);
    private final SpecificationGenerator generator;
    private final RuleBasedSpecificationValidator validator;

    SpecificationServiceImpl(List<SpecificationGenerator> generators, String generatorName,
                             RuleBasedSpecificationValidator validator) {
        this.generator = generators.stream()
                .filter(g -> g.name().equals(generatorName))
                .findFirst()
                .orElseThrow(() -> new IllegalStateException("No SpecificationGenerator with name [%s] available, known: %s"
                        .formatted(generatorName, generators.stream().map(SpecificationGenerator::name)
                                .collect(Collectors.joining(", ")))));
        this.validator = validator;
        LOGGER.info("Using SpecificationGenerator [{}] in version [{}]", generator.name(), generator.version());
    }

    @Override
    public Specification generate(SpecificationRequest request) {
        Specification specification;
        try {
            specification = generator.generate(request);
        } catch (SpecificationGenerationException e) {
            throw e;
        } catch (IllegalArgumentException e) {
            throw new SpecificationGenerationException("Generator [%s] rejected the request: %s"
                    .formatted(generator.name(), e.getMessage()), e);
        }
        if (specification == null) {
            throw new SpecificationGenerationException("Generator [%s] returned no specification".formatted(generator.name()));
        }
        return specification;
    }

    @Override
    public ValidationReport validate(SpecificationRequest request, Specification specification) {
        return validator.validate(request, specification);
    }
}
