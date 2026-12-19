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
package org.openplatform.camunda.integration;

/**
 * Identifiers of the BPMN model {@code processes/work-item-processing.bpmn}. Changing a value requires a change of the
 * model and vice versa.
 */
public final class ProcessConstants {

    /** BPMN process id. */
    public static final String PROCESS_ID = "openplatform-work-item-processing";
    /** Name of the message that starts the process. */
    public static final String MESSAGE_WORK_ITEM_SUBMITTED = "openplatform.work-item.submitted";

    /** Job type: bind the WorkItem to the process instance. */
    public static final String JOB_START_PROCESSING = "openplatform.work-item.start-processing";
    /** Job type: generate a specification. */
    public static final String JOB_GENERATE_SPECIFICATION = "openplatform.specification.generate";
    /** Job type: validate a specification. */
    public static final String JOB_VALIDATE_SPECIFICATION = "openplatform.specification.validate";
    /** Job type: store the result. */
    public static final String JOB_STORE_RESULT = "openplatform.work-item.store-result";
    /** Job type: mark the WorkItem as failed. */
    public static final String JOB_MARK_FAILED = "openplatform.work-item.mark-failed";

    /** BPMN error: WorkItem cannot be processed by this instance (duplicate or finished). */
    public static final String ERROR_NOT_PROCESSABLE = "WORK_ITEM_NOT_PROCESSABLE";
    /** BPMN error: specification could not be generated. */
    public static final String ERROR_GENERATION_FAILED = "SPECIFICATION_GENERATION_FAILED";

    /** Process variables. */
    public static final String VAR_WORK_ITEM_ID = "workItemId";
    public static final String VAR_TITLE = "title";
    public static final String VAR_DESCRIPTION = "description";
    public static final String VAR_ACCEPTANCE_CRITERIA = "acceptanceCriteria";
    public static final String VAR_SPECIFICATION = "specification";
    public static final String VAR_VALIDATION = "validation";
    public static final String VAR_EVALUATION = "evaluation";
    public static final String VAR_REVIEW_APPROVED = "reviewApproved";
    public static final String VAR_REVIEW_TIMEOUT = "reviewTimeout";
    public static final String VAR_FAILURE_REASON = "failureReason";

    private ProcessConstants() {
    }
}
