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
 * Integration of Camunda 8: deployment of the BPMN/DMN/form resources, the process start adapter and configuration.
 * <p>
 * Only this module depends on the Camunda API (enforced by ArchUnit). Business logic lives in the business modules,
 * the job workers only translate between process variables and the module APIs (ADR-0005).
 */
package org.openplatform.camunda.integration;
