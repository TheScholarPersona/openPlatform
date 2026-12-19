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

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.openplatform.common.workitems.NewWorkItem;
import org.openplatform.common.workitems.WorkItem;
import org.openplatform.common.workitems.WorkItemStatus;
import org.openplatform.common.workitems.spi.ProcessStartPublisher;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.SimpleTransactionStatus;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class ProcessStartDispatcherTest {

    private static final Instant NOW = Instant.parse("2026-12-19T10:00:00Z");
    private WorkItemRepository repository;
    private ProcessStartPublisher publisher;
    private ProcessStartDispatcher testee;
    private WorkItem workItem;

    @BeforeEach
    void setUp() {
        repository = mock(WorkItemRepository.class);
        publisher = mock(ProcessStartPublisher.class);
        var txManager = mock(PlatformTransactionManager.class);
        when(txManager.getTransaction(any())).thenReturn(new SimpleTransactionStatus());
        var properties = new WorkItemsProperties(new WorkItemsProperties.ProcessStart(
                Duration.ofSeconds(5), 10, Duration.ofSeconds(2), Duration.ofSeconds(30), 3));
        testee = new ProcessStartDispatcher(repository, publisher, mock(ApplicationEventPublisher.class), properties,
                txManager, Clock.fixed(NOW, ZoneOffset.UTC));
        workItem = new WorkItem(UUID.randomUUID(), new NewWorkItem("T", "D", List.of()), null, NOW);
        when(repository.findById(workItem.getId())).thenReturn(Optional.of(workItem));
        when(repository.lockDueForStart(any(), anyInt())).thenReturn(List.of(workItem.getId()));
        when(repository.lockPendingStart(workItem.getId())).thenReturn(Optional.of(workItem.getId()));
    }

    @Test
    void shouldMarkStartAsPublished() {
        when(publisher.publish(any())).thenReturn("process-id");

        testee.dispatch(workItem.getId());

        assertThat(workItem.getStartPublishedAt()).contains(NOW);
        assertThat(workItem.getProcessDefinitionId()).contains("process-id");
    }

    @Test
    void shouldScheduleRetryWithBackoffOnFailure() {
        when(publisher.publish(any())).thenThrow(new IllegalStateException("engine down"));

        assertThat(testee.dispatchBatch()).isEqualTo(1);

        assertThat(workItem.getStartPublishedAt()).isEmpty();
        assertThat(workItem.getStartAttempts()).isEqualTo(1);
        assertThat(workItem.getLastStartError()).hasValueSatisfying(e -> assertThat(e).contains("engine down"));
        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.ACCEPTED);
    }

    @Test
    void shouldFailAfterMaxAttempts() {
        when(publisher.publish(any())).thenThrow(new IllegalStateException("engine down"));

        testee.dispatchBatch();
        testee.dispatchBatch();
        testee.dispatchBatch();

        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.FAILED);
        assertThat(workItem.getFailureReason()).hasValueSatisfying(r -> assertThat(r).contains("3 attempts"));
    }

    @Test
    void backoffShouldGrowExponentiallyUpToTheMaximum() {
        assertThat(testee.backoff(1)).isEqualTo(Duration.ofSeconds(2));
        assertThat(testee.backoff(2)).isEqualTo(Duration.ofSeconds(4));
        assertThat(testee.backoff(4)).isEqualTo(Duration.ofSeconds(16));
        assertThat(testee.backoff(10)).isEqualTo(Duration.ofSeconds(30));
        assertThat(testee.backoff(100)).isEqualTo(Duration.ofSeconds(30));
    }
}
