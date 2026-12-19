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
package org.openplatform.camunda.integration;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

import java.time.Duration;

/**
 * Configuration of the Camunda integration.
 *
 * @param messageTimeToLive How long the start message is buffered by the engine. Within this time a duplicate
 * publication with the same message id is rejected by the engine (deduplication)
 * @param requestTimeout Timeout of a command sent to the engine
 * @param reviewTimeout Time a reviewer has to review a specification (ISO-8601 duration)
 */
@ConfigurationProperties(prefix = "openplatform.camunda")
public record CamundaIntegrationProperties(@DefaultValue("1h") Duration messageTimeToLive,
                                           @DefaultValue("10s") Duration requestTimeout,
                                           @DefaultValue("PT72H") Duration reviewTimeout) {
}
