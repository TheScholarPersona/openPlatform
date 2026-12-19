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
package org.openplatform.common.workitems.spi;

import java.util.List;
import java.util.UUID;

/**
 * Data passed to the process engine when the processing of a WorkItem starts.
 *
 * @param workItemId The WorkItem identifier, also used as correlation and deduplication key
 * @param title Title of the WorkItem
 * @param description Description of the WorkItem
 * @param acceptanceCriteria Acceptance criteria
 */
public record ProcessStartRequest(UUID workItemId, String title, String description, List<String> acceptanceCriteria) {
}
