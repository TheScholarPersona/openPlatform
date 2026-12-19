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
package org.openplatform.common.workitems.events;

import org.openplatform.common.workitems.WorkItemStatus;

import java.time.Instant;
import java.util.UUID;

/**
 * Published (Spring application event) whenever the status of a WorkItem changes, including the creation.
 *
 * @param workItemId The WorkItem identifier
 * @param previousStatus The previous status, {@literal null} on creation
 * @param status The new status
 * @param occurredAt Time of the change
 */
public record WorkItemStatusChangedEvent(UUID workItemId, WorkItemStatus previousStatus, WorkItemStatus status,
                                         Instant occurredAt) {
}
