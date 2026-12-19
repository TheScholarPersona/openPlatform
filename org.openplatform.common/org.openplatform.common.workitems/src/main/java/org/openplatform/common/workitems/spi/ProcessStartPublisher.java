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
package org.openplatform.common.workitems.spi;

/**
 * Extension point to start the processing of a WorkItem in a process engine. Implemented by the Camunda integration.
 * <p>
 * Implementations must be idempotent: the same request may be published more than once (at-least-once outbox
 * delivery), but must not lead to more than one active process instance per WorkItem.
 */
public interface ProcessStartPublisher {

    /**
     * Publish the start request.
     *
     * @param request The request
     * @return The id of the process definition that will be started
     * @throws RuntimeException If the request could not be published; the outbox will retry later
     */
    String publish(ProcessStartRequest request);
}
