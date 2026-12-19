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
import com.fasterxml.jackson.annotation.JsonRawValue;

/**
 * Result of a WorkItem.
 *
 * @param decision Evaluation decision: APPROVED, REJECTED or REVIEW
 * @param summary Summary
 * @param specification Generated specification (JSON object)
 * @param validation Validation report (JSON object)
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record WorkItemResultVO(String decision, String summary, @JsonRawValue String specification,
                               @JsonRawValue String validation) {
}
