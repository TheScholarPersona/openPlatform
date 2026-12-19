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
 * Thrown if an idempotency key is reused with a different payload.
 */
public class IdempotencyConflictException extends ConflictException {

    public static final String ERROR_CODE = "IDEMPOTENCY_KEY_REUSED";

    public IdempotencyConflictException(String key) {
        super(ERROR_CODE, "The Idempotency-Key [%s] was already used with a different payload".formatted(key));
    }
}
