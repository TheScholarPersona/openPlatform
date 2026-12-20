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
package org.openplatform.ai.agents.impl;

import org.openplatform.ai.agents.AgentProfile;
import org.openplatform.ai.models.LanguageModels;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.io.ResourceLoader;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Spring configuration of the agent module. Validates all agent profiles at startup, an invalid profile prevents the
 * start of the application.
 */
@Configuration(proxyBeanMethods = false)
@EnableConfigurationProperties(AgentsProperties.class)
class AgentsConfiguration {

    private static final Logger LOGGER = LoggerFactory.getLogger(AgentsConfiguration.class);

    @Bean
    DefaultAgentRunner agentRunner(AgentsProperties properties, LanguageModels models, ResourceLoader resourceLoader) {
        return new DefaultAgentRunner(profiles(properties, models, resourceLoader), models, Clock.systemUTC());
    }

    static Map<String, AgentProfile> profiles(AgentsProperties properties, LanguageModels models,
                                              ResourceLoader resourceLoader) {
        var profiles = new LinkedHashMap<String, AgentProfile>();
        properties.profiles().forEach((id, p) -> {
            if (p.tools() != null && !p.tools().isEmpty()) {
                throw new IllegalStateException("Agent [%s]: tools are not supported yet, but configured: %s".formatted(id, p.tools()));
            }
            var modelProfile = models.profile(p.modelProfile());
            if (p.costLimit() != null && modelProfile.pricing().isFree()) {
                LOGGER.warn("Agent [{}] has a cost limit, but model profile [{}] has no pricing; the limit has no effect",
                        id, p.modelProfile());
            }
            profiles.put(id, new AgentProfile(id, p.role(), p.version(), load(id, p.instructions(), resourceLoader),
                    p.modelProfile(), p.capabilities(), p.costLimit(), p.timeLimit(), p.maxOutputTokens(), p.maxAttempts()));
            LOGGER.info("Agent [{}] ({}) version [{}] configured with model profile [{}], cost limit [{} {}], time limit [{}]",
                    id, p.role(), p.version(), p.modelProfile(), p.costLimit(), modelProfile.pricing().currency(), p.timeLimit());
        });
        return profiles;
    }

    private static String load(String id, String location, ResourceLoader resourceLoader) {
        var resource = resourceLoader.getResource(location);
        if (!resource.exists()) {
            throw new IllegalStateException("Agent [%s]: instructions [%s] not found".formatted(id, location));
        }
        try (var in = resource.getInputStream()) {
            return new String(in.readAllBytes(), StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new UncheckedIOException("Agent [%s]: cannot read instructions [%s]".formatted(id, location), e);
        }
    }
}
