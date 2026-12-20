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

import org.openplatform.ai.agents.AgentRunner;
import org.openplatform.factory.requirements.SpecificationService;
import org.openplatform.factory.requirements.spi.SpecificationGenerator;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.List;

/**
 * Spring configuration of the requirements module.
 */
@Configuration(proxyBeanMethods = false)
class RequirementsConfiguration {

    @Bean
    SpecificationGenerator deterministicSpecificationGenerator() {
        return new DeterministicSpecificationGenerator();
    }

    /**
     * The AI generator is only created when it is selected, so that no model configuration is needed otherwise.
     */
    @Bean
    @ConditionalOnProperty(name = "openplatform.factory.requirements.generator", havingValue = BusinessAnalystSpecificationGenerator.NAME)
    SpecificationGenerator businessAnalystSpecificationGenerator(AgentRunner agentRunner,
            @Value("${openplatform.factory.requirements.agent:business-analyst}") String agentId) {
        return new BusinessAnalystSpecificationGenerator(agentRunner, agentId);
    }

    @Bean
    SpecificationService specificationService(List<SpecificationGenerator> generators,
            @Value("${openplatform.factory.requirements.generator:deterministic}") String generatorName) {
        return new SpecificationServiceImpl(generators, generatorName, new RuleBasedSpecificationValidator());
    }
}
