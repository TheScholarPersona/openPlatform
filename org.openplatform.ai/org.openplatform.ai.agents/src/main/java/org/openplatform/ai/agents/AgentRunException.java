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
package org.openplatform.ai.agents;

import org.openplatform.core.exception.OpenPlatformException;

/**
 * Base type of business failures of an agent run. Carries the execution record up to the failure, so that the cost
 * of a failed run stays traceable.
 */
public abstract class AgentRunException extends OpenPlatformException {

    private final transient AgentExecution execution;

    protected AgentRunException(String errorCode, String message, AgentExecution execution) {
        super(errorCode, message);
        this.execution = execution;
    }

    /**
     * @return The execution record up to the failure
     */
    public AgentExecution getExecution() {
        return execution;
    }
}
