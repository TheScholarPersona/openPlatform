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
package org.openplatform.common.workitems;

import java.util.UUID;

/**
 * Public API of the work item module. All operations are idempotent where a retry by a client or by the process
 * engine (at-least-once delivery of jobs) is possible.
 */
public interface WorkItemService {

    /**
     * Accept a new WorkItem. The WorkItem is stored and the start of the process is registered in the same
     * transaction; the process is started asynchronously afterwards (transactional outbox, ADR-0007).
     *
     * @param input The input data
     * @param idempotencyKey An optional client supplied key. A repeated call with the same key and the same payload
     * returns the existing WorkItem
     * @return The result containing the WorkItem and whether it was newly created
     * @throws IdempotencyConflictException If the key was used with a different payload
     */
    CreationResult create(NewWorkItem input, String idempotencyKey);

    /**
     * Find a WorkItem.
     *
     * @param id The identifier
     * @return The WorkItem
     * @throws WorkItemNotFoundException If it does not exist
     */
    WorkItem findById(UUID id);

    /**
     * Bind the WorkItem to a process instance and change to {@link WorkItemStatus#PROCESSING}. Idempotent for the same
     * process instance.
     *
     * @param id The identifier
     * @param processInstanceKey The key of the calling process instance
     * @return The current WorkItem
     * @throws WorkItemNotProcessableException If the WorkItem is already finished or bound to another process instance
     */
    WorkItem startProcessing(UUID id, long processInstanceKey);

    /**
     * Store the final result. Idempotent: a repeated call by the same process instance with the same final status has
     * no effect.
     *
     * @param id The identifier
     * @param processInstanceKey The key of the calling process instance
     * @param result The result
     * @return The current WorkItem
     * @throws WorkItemNotProcessableException If the WorkItem is bound to another process instance or already
     * finished with a different status
     */
    WorkItem finish(UUID id, long processInstanceKey, WorkItemResult result);

    /**
     * Result of {@link #create(NewWorkItem, String)}.
     *
     * @param workItem The WorkItem
     * @param created {@literal true} if it was created by this call, {@literal false} on an idempotent replay
     */
    record CreationResult(WorkItem workItem, boolean created) {
    }
}
