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

import org.openplatform.core.exception.OpenPlatformException;

/**
 * Business error: a specification could not be generated. Retrying with the same input will not help.
 */
public class SpecificationGenerationException extends OpenPlatformException {

    public static final String ERROR_CODE = "SPECIFICATION_GENERATION_FAILED";

    public SpecificationGenerationException(String message) {
        super(ERROR_CODE, message);
    }

    public SpecificationGenerationException(String message, Throwable cause) {
        super(ERROR_CODE, message, cause);
    }
}
