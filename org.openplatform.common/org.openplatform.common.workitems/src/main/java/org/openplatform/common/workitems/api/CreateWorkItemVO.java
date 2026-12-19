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

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.List;

/**
 * Request body to create a WorkItem.
 *
 * @param title Short title (required, max. 200 characters)
 * @param description Description of the requested result (required, max. 10000 characters)
 * @param acceptanceCriteria Acceptance criteria (optional, max. 50 entries with max. 1000 characters each)
 */
public record CreateWorkItemVO(
        @NotBlank @Size(max = 200) String title,
        @NotBlank @Size(max = 10_000) String description,
        @Size(max = 50) List<@NotBlank @Size(max = 1000) String> acceptanceCriteria) {
}
