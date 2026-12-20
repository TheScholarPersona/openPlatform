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

import org.openplatform.ai.agents.AgentExecution;
import org.openplatform.ai.agents.AgentRunException;
import org.openplatform.ai.agents.AgentRunner;
import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.Specification.AcceptanceTest;
import org.openplatform.factory.requirements.Specification.GenerationKind;
import org.openplatform.factory.requirements.Specification.Provenance;
import org.openplatform.factory.requirements.Specification.Requirement;
import org.openplatform.factory.requirements.SpecificationGenerationException;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.spi.SpecificationGenerator;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * Generator backed by the AI agent "Business Analyst" (ADR-0013). The agent only produces a proposal: the reference
 * is taken from the request, the result is validated independently and AI generated specifications always need a
 * manual review (DMN {@code openplatform-specification-evaluation}).
 * <p>
 * Not deterministic: a repeated job execution may produce a different specification and causes cost again. Only the
 * result of the process instance that is bound to the WorkItem is stored.
 */
class BusinessAnalystSpecificationGenerator implements SpecificationGenerator {

    static final String NAME = "business-analyst";
    private final AgentRunner agentRunner;
    private final String agentId;
    private final JsonMapper mapper = JsonMapper.builder().build();

    BusinessAnalystSpecificationGenerator(AgentRunner agentRunner, String agentId) {
        this.agentRunner = agentRunner;
        this.agentId = agentId;
        // fail fast if the agent is not configured
        agentRunner.profile(agentId);
    }

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public String version() {
        return agentRunner.profile(agentId).version();
    }

    @Override
    public Specification generate(SpecificationRequest request) {
        var input = mapper.writeValueAsString(Map.of(
                "title", request.title(),
                "description", request.description(),
                "acceptanceCriteria", request.acceptanceCriteria()));
        try {
            var result = agentRunner.run(agentId, input, AnalystOutput.class);
            return toSpecification(request, result.output(), result.execution());
        } catch (AgentRunException e) {
            var execution = e.getExecution();
            throw new SpecificationGenerationException("Agent [%s] failed: %s%s".formatted(agentId, e.getMessage(),
                    execution == null ? "" : " (cost %s %s)".formatted(execution.cost(), execution.currency())), e);
        }
    }

    private Specification toSpecification(SpecificationRequest request, AnalystOutput output, AgentExecution execution) {
        var title = output.title() == null || output.title().isBlank() ? request.title().strip() : output.title().strip();
        var requirements = nonNull(output.requirements()).stream()
                .filter(Objects::nonNull)
                .map(r -> new Requirement(r.id(), r.text(), r.source()))
                .toList();
        var tests = nonNull(output.acceptanceTests()).stream()
                .filter(Objects::nonNull)
                .map(t -> new AcceptanceTest(t.id(), t.criterion(), t.verifies()))
                .toList();
        var questions = nonNull(output.openQuestions()).stream().filter(Objects::nonNull).toList();
        var provenance = new Provenance(GenerationKind.AI, execution.agentId(), execution.agentVersion(),
                execution.provider(), execution.model(), execution.attempts(), execution.inputTokens(),
                execution.outputTokens(), execution.usageEstimated(), execution.cost(), execution.currency(),
                execution.duration().toMillis());
        return new Specification(request.reference(), title, output.summary(), requirements, tests, questions, NAME,
                execution.agentVersion(), provenance);
    }

    private static <T> List<T> nonNull(List<T> list) {
        return list == null ? List.of() : list;
    }

    /**
     * Output format of the agent, see {@code agents/business-analyst.md}.
     */
    record AnalystOutput(String title, String summary, List<RequirementOutput> requirements,
                         List<AcceptanceTestOutput> acceptanceTests, List<String> openQuestions) {
    }

    record RequirementOutput(String id, String text, String source) {
    }

    record AcceptanceTestOutput(String id, String criterion, List<String> verifies) {
    }
}
