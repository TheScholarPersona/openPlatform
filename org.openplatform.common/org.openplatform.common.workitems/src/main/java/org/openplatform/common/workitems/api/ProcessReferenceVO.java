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

/**
 * Reference to the process that processes a WorkItem.
 *
 * @param processDefinitionId BPMN process id
 * @param processInstanceKey Key of the process instance (as string, exceeds the JavaScript number range)
 * @param startPublishedAt Time the process start was published
 * @param startAttempts Number of failed start attempts
 * @param lastStartError Last error while starting the process
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record ProcessReferenceVO(String processDefinitionId, String processInstanceKey, Instant startPublishedAt,
                                 int startAttempts, String lastStartError) {
}
