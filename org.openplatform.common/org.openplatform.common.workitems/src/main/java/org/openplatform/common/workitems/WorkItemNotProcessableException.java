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

import org.openplatform.core.exception.ConflictException;

/**
 * Thrown if a processing step is requested for a {@link WorkItem} that is in an incompatible state or is processed
 * by another process instance. This is a business error, retrying does not help.
 */
public class WorkItemNotProcessableException extends ConflictException {

    public static final String ERROR_CODE = "WORK_ITEM_NOT_PROCESSABLE";

    public WorkItemNotProcessableException(String message) {
        super(ERROR_CODE, message);
    }
}
