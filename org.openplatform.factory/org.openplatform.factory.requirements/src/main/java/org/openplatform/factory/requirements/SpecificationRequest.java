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
package org.openplatform.factory.requirements;

import java.util.List;
import java.util.Objects;

/**
 * Input for the generation of a specification.
 *
 * @param reference Reference to the origin, e.g. the WorkItem id
 * @param title Title of the order
 * @param description Description of the order
 * @param acceptanceCriteria Acceptance criteria of the order
 */
public record SpecificationRequest(String reference, String title, String description, List<String> acceptanceCriteria) {

    public SpecificationRequest {
        Objects.requireNonNull(reference, "reference");
        title = title == null ? "" : title;
        description = description == null ? "" : description;
        acceptanceCriteria = acceptanceCriteria == null ? List.of() : List.copyOf(acceptanceCriteria);
    }
}
