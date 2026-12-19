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

import io.camunda.client.annotation.Deployment;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

/**
 * Deploys the process resources at startup. The engine creates a new version of a resource only if its content
 * changed; running instances continue on the version they were started with (process versioning, ADR-0005).
 */
@Configuration(proxyBeanMethods = false)
@EnableConfigurationProperties(CamundaIntegrationProperties.class)
@Deployment(resources = {
        "classpath*:/processes/*.bpmn",
        "classpath*:/decisions/*.dmn",
        "classpath*:/forms/*.form"
})
class CamundaIntegrationConfiguration {
}
