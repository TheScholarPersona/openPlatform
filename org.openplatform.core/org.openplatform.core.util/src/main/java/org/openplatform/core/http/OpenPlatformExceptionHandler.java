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
package org.openplatform.core.http;

import org.openplatform.core.exception.ConflictException;
import org.openplatform.core.exception.NotFoundException;
import org.openplatform.core.exception.OpenPlatformException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/**
 * Maps OpenPlatform exceptions onto RFC 9457 problem details. Every response carries the stable {@code errorCode}.
 * <p>
 * Corresponds to {@code org.openwms.core.http.AbstractWebController} in OpenWMS, but uses the Spring standard
 * {@link ProblemDetail} instead of a proprietary response type.
 */
@RestControllerAdvice
public class OpenPlatformExceptionHandler {

    /** Property name of the error code in problem detail responses. */
    public static final String ERROR_CODE = "errorCode";
    private static final Logger LOGGER = LoggerFactory.getLogger(OpenPlatformExceptionHandler.class);

    @ExceptionHandler(NotFoundException.class)
    ProblemDetail handleNotFound(NotFoundException ex) {
        LOGGER.debug("[P] Resource not found: {}", ex.getMessage());
        return toProblem(HttpStatus.NOT_FOUND, ex);
    }

    @ExceptionHandler(ConflictException.class)
    ProblemDetail handleConflict(ConflictException ex) {
        LOGGER.info("[P] Conflict [{}]: {}", ex.getErrorCode(), ex.getMessage());
        return toProblem(HttpStatus.CONFLICT, ex);
    }

    @ExceptionHandler(OpenPlatformException.class)
    ProblemDetail handleOther(OpenPlatformException ex) {
        LOGGER.error("[P] Unexpected business exception [{}]", ex.getErrorCode(), ex);
        return toProblem(HttpStatus.UNPROCESSABLE_CONTENT, ex);
    }

    private static ProblemDetail toProblem(HttpStatus status, OpenPlatformException ex) {
        var problem = ProblemDetail.forStatusAndDetail(status, ex.getMessage());
        problem.setProperty(ERROR_CODE, ex.getErrorCode());
        return problem;
    }
}
