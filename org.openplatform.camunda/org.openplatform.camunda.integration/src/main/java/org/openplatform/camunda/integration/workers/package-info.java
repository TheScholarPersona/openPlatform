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
/**
 * Camunda job workers. They map process variables to calls of the business module APIs and translate business
 * exceptions into BPMN errors. Technical exceptions are rethrown and lead to a retry of the job; after the retries are
 * exhausted an incident is raised in Camunda Operate.
 * <p>
 * All workers are idempotent, because Camunda delivers jobs at least once.
 */
package org.openplatform.camunda.integration.workers;
