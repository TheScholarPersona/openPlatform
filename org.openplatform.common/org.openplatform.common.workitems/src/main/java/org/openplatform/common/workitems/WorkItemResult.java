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

import java.util.Objects;

/**
 * Final result of the processing of a {@link WorkItem}.
 *
 * @param status Final status, must be terminal
 * @param decision Decision of the evaluation, e.g. {@code APPROVED}
 * @param summary Human readable summary
 * @param specificationJson The generated specification (JSON), may be {@literal null}
 * @param validationJson The validation report (JSON), may be {@literal null}
 */
public record WorkItemResult(WorkItemStatus status, String decision, String summary, String specificationJson,
                             String validationJson) {

    public WorkItemResult {
        Objects.requireNonNull(status, "status");
        if (!status.isTerminal()) {
            throw new IllegalArgumentException("A result requires a terminal status but was " + status);
        }
    }
}
