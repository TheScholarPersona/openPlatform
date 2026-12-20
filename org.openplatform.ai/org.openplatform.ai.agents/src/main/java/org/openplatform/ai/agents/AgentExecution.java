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

import java.math.BigDecimal;
import java.time.Duration;

/**
 * Record of one agent run: which agent and model produced a result, at which cost.
 *
 * @param agentId Agent id
 * @param agentVersion Version of the agent profile
 * @param role Role of the agent
 * @param provider Model provider
 * @param model Model that answered
 * @param attempts Number of model requests
 * @param inputTokens Input tokens of all requests
 * @param outputTokens Output tokens of all requests
 * @param usageEstimated {@literal true} if at least one usage was estimated
 * @param cost Cost of all requests
 * @param currency Currency of the cost
 * @param duration Duration of the run
 */
public record AgentExecution(String agentId, String agentVersion, String role, String provider, String model,
                             int attempts, long inputTokens, long outputTokens, boolean usageEstimated,
                             BigDecimal cost, String currency, Duration duration) {
}
