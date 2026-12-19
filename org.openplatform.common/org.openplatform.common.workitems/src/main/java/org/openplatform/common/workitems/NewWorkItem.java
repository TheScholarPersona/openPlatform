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

import org.openplatform.core.util.Hashing;

import java.util.List;
import java.util.Objects;

/**
 * Input data of a new {@link WorkItem}.
 *
 * @param title Short title
 * @param description Description of the requested result
 * @param acceptanceCriteria Ordered acceptance criteria, may be empty
 */
public record NewWorkItem(String title, String description, List<String> acceptanceCriteria) {

    public NewWorkItem {
        Objects.requireNonNull(title, "title");
        Objects.requireNonNull(description, "description");
        acceptanceCriteria = acceptanceCriteria == null ? List.of() : List.copyOf(acceptanceCriteria);
    }

    /**
     * Calculate a stable fingerprint of the content. Used to detect a reused idempotency key with a different payload.
     *
     * @return SHA-256 hex hash
     */
    public String fingerprint() {
        var sb = new StringBuilder();
        sb.append(title.strip()).append('\u001F').append(description.strip());
        acceptanceCriteria.forEach(c -> sb.append('\u001E').append(c.strip()));
        return Hashing.sha256Hex(sb.toString());
    }
}
