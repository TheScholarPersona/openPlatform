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
import io.camunda.client.annotation.ProcessInstanceKey;
import io.camunda.client.annotation.Variable;
import io.camunda.client.api.JsonMapper;
import io.camunda.client.exception.CamundaError;
import org.openplatform.camunda.integration.CamundaIntegrationProperties;
import org.openplatform.common.workitems.WorkItemNotFoundException;
import org.openplatform.common.workitems.WorkItemNotProcessableException;
import org.openplatform.common.workitems.WorkItemOutcomePolicy;
import org.openplatform.common.workitems.WorkItemResult;
import org.openplatform.common.workitems.WorkItemService;
import org.openplatform.common.workitems.WorkItemStatus;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.UUID;

import static org.openplatform.camunda.integration.ProcessConstants.ERROR_NOT_PROCESSABLE;
import static org.openplatform.camunda.integration.ProcessConstants.JOB_MARK_FAILED;
import static org.openplatform.camunda.integration.ProcessConstants.JOB_START_PROCESSING;
import static org.openplatform.camunda.integration.ProcessConstants.JOB_STORE_RESULT;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_EVALUATION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_FAILURE_REASON;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_REVIEW_APPROVED;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_REVIEW_TIMEOUT;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_SPECIFICATION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_VALIDATION;
import static org.openplatform.camunda.integration.ProcessConstants.VAR_WORK_ITEM_ID;

/**
 * Job workers that change the state of a WorkItem.
 * <p>
 * Must be public: the Camunda SDK invokes the worker methods reflectively.
 */
@Component
public class WorkItemJobWorkers {

    private static final Logger LOGGER = LoggerFactory.getLogger(WorkItemJobWorkers.class);
    private final WorkItemService workItemService;
    private final CamundaIntegrationProperties properties;
    private final JsonMapper jsonMapper;

    WorkItemJobWorkers(WorkItemService workItemService, CamundaIntegrationProperties properties, JsonMapper jsonMapper) {
        this.workItemService = workItemService;
        this.properties = properties;
        this.jsonMapper = jsonMapper;
    }

    /**
     * Bind the WorkItem to this process instance. A second process instance for the same WorkItem (duplicate start)
     * ends with the BPMN error {@value org.openplatform.camunda.integration.ProcessConstants#ERROR_NOT_PROCESSABLE}.
     */
    @JobWorker(type = JOB_START_PROCESSING)
    public Map<String, Object> startProcessing(@Variable(name = VAR_WORK_ITEM_ID) String workItemId,
                                               @ProcessInstanceKey long processInstanceKey) {
        try {
            workItemService.startProcessing(parse(workItemId), processInstanceKey);
        } catch (WorkItemNotProcessableException | WorkItemNotFoundException e) {
            LOGGER.warn("Process instance [{}] discarded: {}", processInstanceKey, e.getMessage());
            throw CamundaError.bpmnError(ERROR_NOT_PROCESSABLE, e.getMessage());
        }
        return Map.of(VAR_REVIEW_TIMEOUT, properties.reviewTimeout().toString());
    }

    /**
     * Store the final result. The final status is determined by the {@link WorkItemOutcomePolicy}.
     */
    @JobWorker(type = JOB_STORE_RESULT)
    public void storeResult(@Variable(name = VAR_WORK_ITEM_ID) String workItemId,
                            @Variable(name = VAR_SPECIFICATION) Object specification,
                            @Variable(name = VAR_VALIDATION) Object validation,
                            @Variable(name = VAR_EVALUATION) String evaluation,
                            @Variable(name = VAR_REVIEW_APPROVED, optional = true) Boolean reviewApproved,
                            @ProcessInstanceKey long processInstanceKey) {
        var outcome = WorkItemOutcomePolicy.resolve(evaluation, reviewApproved);
        var result = new WorkItemResult(outcome.status(), evaluation, outcome.summary(), toJson(specification),
                toJson(validation));
        finish(workItemId, processInstanceKey, result);
    }

    /**
     * Mark the WorkItem as failed after a business error in a previous step.
     */
    @JobWorker(type = JOB_MARK_FAILED)
    public void markFailed(@Variable(name = VAR_WORK_ITEM_ID) String workItemId,
                           @Variable(name = VAR_FAILURE_REASON, optional = true) String failureReason,
                           @ProcessInstanceKey long processInstanceKey) {
        var reason = failureReason == null || failureReason.isBlank() ? "Processing failed" : failureReason;
        finish(workItemId, processInstanceKey, new WorkItemResult(WorkItemStatus.FAILED, null, reason, null, null));
    }

    private void finish(String workItemId, long processInstanceKey, WorkItemResult result) {
        try {
            workItemService.finish(parse(workItemId), processInstanceKey, result);
        } catch (WorkItemNotProcessableException | WorkItemNotFoundException e) {
            // Not caught in the model on purpose: raises an incident, because this indicates an inconsistency
            throw CamundaError.bpmnError(ERROR_NOT_PROCESSABLE, e.getMessage());
        }
    }

    private String toJson(Object value) {
        return value == null ? null : jsonMapper.toJson(value);
    }

    private static UUID parse(String workItemId) {
        try {
            return UUID.fromString(workItemId);
        } catch (IllegalArgumentException | NullPointerException e) {
            throw new WorkItemNotProcessableException("Invalid WorkItem id [%s]".formatted(workItemId));
        }
    }
}
