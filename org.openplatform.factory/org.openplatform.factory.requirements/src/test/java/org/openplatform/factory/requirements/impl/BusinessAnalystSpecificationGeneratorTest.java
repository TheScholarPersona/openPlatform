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

import org.junit.jupiter.api.Test;
import org.openplatform.ai.agents.AgentExecution;
import org.openplatform.ai.agents.AgentLimitExceededException;
import org.openplatform.ai.agents.AgentProfile;
import org.openplatform.ai.agents.AgentResult;
import org.openplatform.ai.agents.AgentRunner;
import org.openplatform.ai.models.ModelUnavailableException;
import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.SpecificationGenerationException;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.impl.BusinessAnalystSpecificationGenerator.AcceptanceTestOutput;
import org.openplatform.factory.requirements.impl.BusinessAnalystSpecificationGenerator.AnalystOutput;
import org.openplatform.factory.requirements.impl.BusinessAnalystSpecificationGenerator.RequirementOutput;

import java.math.BigDecimal;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.function.Supplier;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class BusinessAnalystSpecificationGeneratorTest {

    private static final SpecificationRequest REQUEST = new SpecificationRequest("wi-1", "Kundenportal",
            "Kunden sollen Rechnungen herunterladen können.", List.of("Rechnungen werden als PDF angezeigt"));
    private static final AgentExecution EXECUTION = new AgentExecution("business-analyst", "3", "Business Analyst",
            "openai", "gpt-test", 1, 900, 400, false, new BigDecimal("0.0123"), "USD", Duration.ofMillis(1500));

    /** Agent runner that returns a scripted result and records the inputs. */
    static final class StubRunner implements AgentRunner {
        final List<String> inputs = new ArrayList<>();
        final Supplier<Object> answer;

        StubRunner(Supplier<Object> answer) {
            this.answer = answer;
        }

        @Override
        public Set<String> agentIds() {
            return Set.of("business-analyst");
        }

        @Override
        public AgentProfile profile(String agentId) {
            if (!"business-analyst".equals(agentId)) {
                throw new IllegalArgumentException("unknown agent " + agentId);
            }
            return new AgentProfile(agentId, "Business Analyst", "3", "instructions", "default", List.of(), null,
                    Duration.ofMinutes(1), 1000, 2);
        }

        @Override
        @SuppressWarnings("unchecked")
        public <T> AgentResult<T> run(String agentId, String input, Class<T> outputType) {
            inputs.add(input);
            return new AgentResult<>((T) answer.get(), EXECUTION);
        }
    }

    private static AnalystOutput output() {
        return new AnalystOutput("Rechnungsdownload", "Kunden laden Rechnungen herunter.",
                List.of(new RequirementOutput("REQ-1", "Kunden können Rechnungen herunterladen.", "DESCRIPTION"),
                        new RequirementOutput("REQ-2", "Rechnungen werden als PDF angezeigt", "ACCEPTANCE_CRITERION")),
                List.of(new AcceptanceTestOutput("AT-1", "Rechnungen werden als PDF angezeigt", List.of("REQ-2"))),
                List.of("Welche Rechnungen (Zeitraum) sollen verfügbar sein?"));
    }

    @Test
    void shouldMapAgentOutputAndRecordProvenance() {
        var runner = new StubRunner(BusinessAnalystSpecificationGeneratorTest::output);
        var testee = new BusinessAnalystSpecificationGenerator(runner, "business-analyst");

        var specification = testee.generate(REQUEST);

        assertThat(testee.name()).isEqualTo("business-analyst");
        assertThat(testee.version()).isEqualTo("3");
        assertThat(specification.reference()).isEqualTo("wi-1");
        assertThat(specification.title()).isEqualTo("Rechnungsdownload");
        assertThat(specification.requirements()).hasSize(2);
        assertThat(specification.acceptanceTests().getFirst().verifies()).containsExactly("REQ-2");
        assertThat(specification.openQuestions()).hasSize(1);
        assertThat(specification.generator()).isEqualTo("business-analyst");
        assertThat(specification.generatorVersion()).isEqualTo("3");
        var provenance = specification.provenance();
        assertThat(provenance.kind()).isEqualTo(Specification.GenerationKind.AI);
        assertThat(provenance.agent()).isEqualTo("business-analyst");
        assertThat(provenance.model()).isEqualTo("gpt-test");
        assertThat(provenance.cost()).isEqualByComparingTo("0.0123");
        assertThat(provenance.inputTokens()).isEqualTo(900);
        assertThat(provenance.durationMillis()).isEqualTo(1500);
    }

    @Test
    void shouldPassOrderAsJsonData() {
        var runner = new StubRunner(BusinessAnalystSpecificationGeneratorTest::output);

        new BusinessAnalystSpecificationGenerator(runner, "business-analyst").generate(REQUEST);

        assertThat(runner.inputs.getFirst())
                .startsWith("{").endsWith("}")
                .contains("\"title\":\"Kundenportal\"", "\"acceptanceCriteria\":[\"Rechnungen werden als PDF angezeigt\"]")
                .doesNotContain("wi-1");
    }

    @Test
    void shouldTolerateMissingParts() {
        var runner = new StubRunner(() -> new AnalystOutput(" ", null, null, null, null));

        var specification = new BusinessAnalystSpecificationGenerator(runner, "business-analyst").generate(REQUEST);

        assertThat(specification.title()).isEqualTo("Kundenportal");
        assertThat(specification.requirements()).isEmpty();
        // the independent validator rejects this result
        var report = new RuleBasedSpecificationValidator().validate(REQUEST, specification);
        assertThat(report.valid()).isFalse();
    }

    @Test
    void shouldTranslateAgentFailuresIntoBusinessErrors() {
        var runner = new StubRunner(() -> {
            throw new AgentLimitExceededException("cost limit", EXECUTION);
        });

        assertThatThrownBy(() -> new BusinessAnalystSpecificationGenerator(runner, "business-analyst").generate(REQUEST))
                .isInstanceOf(SpecificationGenerationException.class)
                .hasMessageContaining("cost limit")
                .hasMessageContaining("0.0123 USD");
    }

    @Test
    void shouldPropagateTechnicalFailures() {
        var runner = new StubRunner(() -> {
            throw new ModelUnavailableException("timeout", null);
        });

        assertThatThrownBy(() -> new BusinessAnalystSpecificationGenerator(runner, "business-analyst").generate(REQUEST))
                .isInstanceOf(ModelUnavailableException.class);
    }

    @Test
    void shouldFailFastForUnknownAgent() {
        var runner = new StubRunner(BusinessAnalystSpecificationGeneratorTest::output);

        assertThatThrownBy(() -> new BusinessAnalystSpecificationGenerator(runner, "unknown"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void shipsInstructionsWithOutputFormat() throws Exception {
        try (var in = getClass().getResourceAsStream("/agents/business-analyst.md")) {
            assertThat(in).isNotNull();
            var text = new String(in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
            assertThat(text).contains("\"acceptanceTests\"", "verbatim", "openQuestions");
        }
    }
}
