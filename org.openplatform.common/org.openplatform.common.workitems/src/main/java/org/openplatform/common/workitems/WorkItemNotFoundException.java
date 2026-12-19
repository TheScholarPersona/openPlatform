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

import org.openplatform.core.exception.NotFoundException;

import java.util.UUID;

/**
 * Thrown if a {@link WorkItem} does not exist.
 */
public class WorkItemNotFoundException extends NotFoundException {

    public static final String ERROR_CODE = "WORK_ITEM_NOT_FOUND";

    public WorkItemNotFoundException(UUID id) {
        super(ERROR_CODE, "WorkItem with id [%s] does not exist".formatted(id));
    }
}
