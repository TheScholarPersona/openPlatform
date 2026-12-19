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
package org.openplatform.common.workitems.api;

import com.fasterxml.jackson.annotation.JsonInclude;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * Representation of a WorkItem.
 *
 * @param id Identifier
 * @param title Title
 * @param description Description
 * @param acceptanceCriteria Acceptance criteria
 * @param status Current status: ACCEPTED, PROCESSING, COMPLETED, REJECTED or FAILED
 * @param createdAt Creation time
 * @param updatedAt Time of the last change
 * @param completedAt Time the WorkItem reached a final status
 * @param process Reference to the process instance
 * @param result The result, available in a final status
 * @param failureReason Reason in status FAILED
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record WorkItemVO(UUID id, String title, String description, List<String> acceptanceCriteria, String status,
                         Instant createdAt, Instant updatedAt, Instant completedAt, ProcessReferenceVO process,
                         WorkItemResultVO result, String failureReason) {
}
