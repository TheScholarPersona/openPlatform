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

import io.camunda.client.api.command.ClientHttpException;
import io.camunda.client.api.command.ClientStatusException;
import io.grpc.Status;
import org.junit.jupiter.api.Test;

import java.util.concurrent.ExecutionException;

import static org.assertj.core.api.Assertions.assertThat;

class CamundaProcessStartPublisherTest {

    @Test
    void shouldDetectDuplicateMessagesOfBothProtocols() {
        assertThat(CamundaProcessStartPublisher.isDuplicate(
                new ExecutionException(new ClientHttpException(409, "Conflict")))).isTrue();
        assertThat(CamundaProcessStartPublisher.isDuplicate(
                new ClientStatusException(Status.ALREADY_EXISTS, null))).isTrue();
        assertThat(CamundaProcessStartPublisher.isDuplicate(
                new ExecutionException(new ClientHttpException(503, "Unavailable")))).isFalse();
        assertThat(CamundaProcessStartPublisher.isDuplicate(new IllegalStateException("x"))).isFalse();
    }
}
