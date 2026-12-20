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

import org.junit.jupiter.api.Test;
import org.openplatform.ai.models.ModelPricing;
import org.openplatform.ai.models.UnknownModelProfileException;
import org.springframework.core.io.DefaultResourceLoader;

import java.math.BigDecimal;
import java.time.Duration;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class AgentsConfigurationTest {

    private final DefaultAgentRunnerTest.ScriptedModels models =
            new DefaultAgentRunnerTest.ScriptedModels(new ModelPricing(BigDecimal.ONE, BigDecimal.ONE, "USD")) {
                @Override
                public org.openplatform.ai.models.ModelProfile profile(String name) {
                    if (!"default".equals(name)) {
                        throw new UnknownModelProfileException(name);
                    }
                    return super.profile(name);
                }
            };

    private static AgentsProperties.Profile profile(String instructions, String modelProfile, List<String> tools) {
        return new AgentsProperties.Profile("Tester", "1", instructions, modelProfile, List.of("testing"), tools,
                new BigDecimal("0.10"), Duration.ofSeconds(30), 500, 2);
    }

    @Test
    void shouldLoadProfileWithInstructions() {
        var properties = new AgentsProperties(Map.of("tester", profile("classpath:agents/test-agent.md", "default", List.of())));

        var profiles = AgentsConfiguration.profiles(properties, models, new DefaultResourceLoader());

        var profile = profiles.get("tester");
        assertThat(profile.instructions()).contains("You are a test agent.");
        assertThat(profile.costLimit()).isEqualByComparingTo("0.10");
        assertThat(profile.capabilities()).containsExactly("testing");
    }

    @Test
    void shouldRejectMissingInstructions() {
        var properties = new AgentsProperties(Map.of("tester", profile("classpath:agents/missing.md", "default", null)));

        assertThatThrownBy(() -> AgentsConfiguration.profiles(properties, models, new DefaultResourceLoader()))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("not found");
    }

    @Test
    void shouldRejectUnknownModelProfile() {
        var properties = new AgentsProperties(Map.of("tester", profile("classpath:agents/test-agent.md", "other", null)));

        assertThatThrownBy(() -> AgentsConfiguration.profiles(properties, models, new DefaultResourceLoader()))
                .isInstanceOf(UnknownModelProfileException.class);
    }

    @Test
    void shouldRejectTools() {
        var properties = new AgentsProperties(Map.of("tester",
                profile("classpath:agents/test-agent.md", "default", List.of("shell"))));

        assertThatThrownBy(() -> AgentsConfiguration.profiles(properties, models, new DefaultResourceLoader()))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("tools are not supported");
    }
}
