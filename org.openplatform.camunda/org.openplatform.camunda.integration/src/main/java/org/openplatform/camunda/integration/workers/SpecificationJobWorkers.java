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
package org.openplatform.camunda.integration.workers;

import io.camunda.client.annotation.JobWorker;
import io.camunda.client.annotation.Variable;
import io.camunda.client.exception.CamundaError;
import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.SpecificationGenerationException;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.SpecificationService;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;

import static org.openplatform.camunda.integration.ProcessConstants.ERROR_GENERATION_FAILED;
import static org.openplatform.camunda.integration.ProcessConstants.JOB_GENERATE_SPECIFICATION;
import static org.openplatform.camunda.integration.ProcessConstants.JOB_VALIDATE_SPECIFICATION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_ACCEPTANCE_CRITERIA;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_DESCRIPTION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_FAILURE_REASON;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_SPECIFICATION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_TITLE;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_VALIDATION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_WORK_ITEM_ID;

/**
 * Job workers of the requirements engineering steps. Both are free of side effects with respect to OpenPlatform state.
 * Validation is deterministic; generation is deterministic for the rule based generator, an AI generator may return a
 * different specification on a repeated execution, but only the result of the bound process instance is stored.
 * <p>
 * Must be public: the Camunda SDK invokes the worker methods reflectively.
 */
@Component
public class SpecificationJobWorkers {

    static final long GENERATION_JOB_TIMEOUT_MILLIS = 10 * 60 * 1000L;
    static final int MAX_PARALLEL_GENERATIONS = 4;
    private final SpecificationService specificationService;

    SpecificationJobWorkers(SpecificationService specificationService) {
        this.specificationService = specificationService;
    }

    /**
     * Generation may call a language model. The job timeout must exceed the time limit of the agent (default 180 s),
     * otherwise the job would be handed to another worker while the first one is still running; the number of
     * parallel generations is limited to bound the cost.
     */
    @JobWorker(type = JOB_GENERATE_SPECIFICATION, timeout = GENERATION_JOB_TIMEOUT_MILLIS, maxJobsActive = MAX_PARALLEL_GENERATIONS)
    public Map<String, Object> generate(@Variable(name = VAR_WORK_ITEM_ID) String workItemId,
                                        @Variable(name = VAR_TITLE) String title,
                                        @Variable(name = VAR_DESCRIPTION) String description,
                                        @Variable(name = VAR_ACCEPTANCE_CRITERIA, optional = true) List<String> acceptanceCriteria) {
        try {
            var specification = specificationService.generate(
                    new SpecificationRequest(workItemId, title, description, acceptanceCriteria));
            return Map.of(VAR_SPECIFICATION, specification);
        } catch (SpecificationGenerationException e) {
            throw CamundaError.bpmnError(ERROR_GENERATION_FAILED, e.getMessage(), Map.of(VAR_FAILURE_REASON, e.getMessage()));
        }
    }

    @JobWorker(type = JOB_VALIDATE_SPECIFICATION)
    public Map<String, Object> validate(@Variable(name = VAR_WORK_ITEM_ID) String workItemId,
                                        @Variable(name = VAR_TITLE) String title,
                                        @Variable(name = VAR_DESCRIPTION) String description,
                                        @Variable(name = VAR_ACCEPTANCE_CRITERIA, optional = true) List<String> acceptanceCriteria,
                                        @Variable(name = VAR_SPECIFICATION) Specification specification) {
        var report = specificationService.validate(
                new SpecificationRequest(workItemId, title, description, acceptanceCriteria), specification);
        return Map.of(VAR_VALIDATION, report);
    }
}
