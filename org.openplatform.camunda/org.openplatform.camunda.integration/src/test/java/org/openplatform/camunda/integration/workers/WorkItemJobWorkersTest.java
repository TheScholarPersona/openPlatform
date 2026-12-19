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
package org.openplatform.camunda.integration.workers;

import io.camunda.client.api.JsonMapper;
import io.camunda.client.exception.BpmnError;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.openplatform.camunda.integration.CamundaIntegrationProperties;
import org.openplatform.common.workitems.WorkItemNotProcessableException;
import org.openplatform.common.workitems.WorkItemResult;
import org.openplatform.common.workitems.WorkItemService;
import org.openplatform.common.workitems.WorkItemStatus;

import java.time.Duration;
import java.util.Map;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class WorkItemJobWorkersTest {

    private final WorkItemService service = mock(WorkItemService.class);
    private final JsonMapper jsonMapper = mock(JsonMapper.class);
    private final WorkItemJobWorkers testee = new WorkItemJobWorkers(service,
            new CamundaIntegrationProperties(Duration.ofHours(1), Duration.ofSeconds(10), Duration.ofHours(72)),
            jsonMapper);

    @Test
    void startProcessingShouldReturnTheReviewTimeout() {
        var id = UUID.randomUUID();

        var variables = testee.startProcessing(id.toString(), 1L);

        verify(service).startProcessing(id, 1L);
        assertThat(variables).containsEntry("reviewTimeout", "PT72H");
    }

    @Test
    void notProcessableWorkItemsShouldEndWithBpmnError() {
        when(service.startProcessing(any(), anyLong())).thenThrow(new WorkItemNotProcessableException("duplicate"));

        assertThatThrownBy(() -> testee.startProcessing(UUID.randomUUID().toString(), 2L))
                .isInstanceOfSatisfying(BpmnError.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo("WORK_ITEM_NOT_PROCESSABLE"));
        assertThatThrownBy(() -> testee.startProcessing("not-a-uuid", 2L)).isInstanceOf(BpmnError.class);
    }

    @Test
    void technicalErrorsShouldBeRethrownForRetry() {
        when(service.startProcessing(any(), anyLong())).thenThrow(new IllegalStateException("database down"));

        assertThatThrownBy(() -> testee.startProcessing(UUID.randomUUID().toString(), 3L))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    void storeResultShouldApplyTheOutcomePolicy() {
        var id = UUID.randomUUID();
        when(jsonMapper.toJson(any())).thenReturn("{}");

        testee.storeResult(id.toString(), Map.of(), Map.of(), "REVIEW", true, 4L);

        var captor = ArgumentCaptor.forClass(WorkItemResult.class);
        verify(service).finish(eq(id), eq(4L), captor.capture());
        assertThat(captor.getValue().status()).isEqualTo(WorkItemStatus.COMPLETED);
        assertThat(captor.getValue().decision()).isEqualTo("REVIEW");
    }

    @Test
    void markFailedShouldUseTheFailureReason() {
        var id = UUID.randomUUID();

        testee.markFailed(id.toString(), "generator broken", 5L);

        var captor = ArgumentCaptor.forClass(WorkItemResult.class);
        verify(service).finish(eq(id), eq(5L), captor.capture());
        assertThat(captor.getValue().status()).isEqualTo(WorkItemStatus.FAILED);
        assertThat(captor.getValue().summary()).isEqualTo("generator broken");
    }
}
