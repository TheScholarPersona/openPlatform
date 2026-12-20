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

import java.util.Set;

/**
 * Runs agents in a controlled way:
 * <ul>
 *     <li>The input is passed as data, enclosed in {@code <input>} tags; the instructions tell the model not to
 *     follow instructions in it.</li>
 *     <li>Before every model request the worst case cost (estimated input, maximum output) is checked against the
 *     cost limit of the profile; a request that could exceed the limit is not sent.</li>
 *     <li>The time limit bounds the whole run including all attempts.</li>
 *     <li>The answer must be a JSON object of the requested type. An invalid answer is corrected by a further
 *     request, up to {@link AgentProfile#maxAttempts()}.</li>
 * </ul>
 * The runner never judges the content of the result; that is the task of an independent validation.
 */
public interface AgentRunner {

    /**
     * @return Ids of all configured agents
     */
    Set<String> agentIds();

    /**
     * Get an agent profile.
     *
     * @param agentId The agent id
     * @return The profile
     * @throws IllegalArgumentException If no such agent is configured
     */
    AgentProfile profile(String agentId);

    /**
     * Run an agent.
     *
     * @param agentId The agent id
     * @param input The input (untrusted data)
     * @param outputType Type of the expected JSON output
     * @param <T> Output type
     * @return The result
     * @throws AgentLimitExceededException If the cost or time limit does not allow a (further) request
     * @throws AgentOutputInvalidException If no valid output was produced within the allowed attempts
     * @throws org.openplatform.ai.models.ModelUnavailableException On a technical failure of the model provider
     */
    <T> AgentResult<T> run(String agentId, String input, Class<T> outputType);
}
