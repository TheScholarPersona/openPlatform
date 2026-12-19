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
package org.openplatform.core.exception;

import java.util.Objects;

/**
 * Base type of all business exceptions of OpenPlatform. Every exception carries a stable, machine-readable
 * {@link #getErrorCode() error code} that is exposed to API clients and written to logs.
 */
public abstract class OpenPlatformException extends RuntimeException {

    private final String errorCode;

    protected OpenPlatformException(String errorCode, String message) {
        super(message);
        this.errorCode = Objects.requireNonNull(errorCode, "errorCode");
    }

    protected OpenPlatformException(String errorCode, String message, Throwable cause) {
        super(message, cause);
        this.errorCode = Objects.requireNonNull(errorCode, "errorCode");
    }

    /**
     * @return The stable error code, e.g. {@code WORK_ITEM_NOT_FOUND}
     */
    public String getErrorCode() {
        return errorCode;
    }
}
