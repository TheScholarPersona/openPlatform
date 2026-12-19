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
package org.openplatform.common.workitems.impl;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

import java.time.Duration;

/**
 * Configuration of the work item module.
 *
 * @param processStart Configuration of the process start outbox
 */
@ConfigurationProperties(prefix = "openplatform.work-items")
record WorkItemsProperties(@DefaultValue ProcessStart processStart) {

    /**
     * @param pollInterval Interval of the outbox poller
     * @param batchSize Maximum number of starts per poll
     * @param initialBackoff Delay before the first retry
     * @param maxBackoff Maximum delay between retries
     * @param maxAttempts Number of attempts after which the WorkItem is marked as FAILED
     */
    record ProcessStart(@DefaultValue("5s") Duration pollInterval,
                        @DefaultValue("20") int batchSize,
                        @DefaultValue("2s") Duration initialBackoff,
                        @DefaultValue("5m") Duration maxBackoff,
                        @DefaultValue("20") int maxAttempts) {
    }
}
