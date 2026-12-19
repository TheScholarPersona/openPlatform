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
import org.openplatform.common.workitems.IdempotencyConflictException;
import org.openplatform.common.workitems.NewWorkItem;
import org.openplatform.common.workitems.WorkItem;
import org.openplatform.common.workitems.WorkItemNotProcessableException;
import org.openplatform.common.workitems.WorkItemResult;
import org.openplatform.common.workitems.WorkItemStatus;
import org.openplatform.common.workitems.events.WorkItemStatusChangedEvent;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.SimpleTransactionStatus;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class WorkItemServiceImplTest {

    private static final Instant NOW = Instant.parse("2026-12-19T10:00:00Z");
    private static final NewWorkItem INPUT = new NewWorkItem("T", "D", List.of("A"));
    private WorkItemRepository repository;
    private ApplicationEventPublisher events;
    private WorkItemServiceImpl testee;

    @BeforeEach
    void setUp() {
        repository = mock(WorkItemRepository.class);
        events = mock(ApplicationEventPublisher.class);
        var txManager = mock(PlatformTransactionManager.class);
        when(txManager.getTransaction(any())).thenReturn(new SimpleTransactionStatus());
        testee = new WorkItemServiceImpl(repository, events, txManager, Clock.fixed(NOW, ZoneOffset.UTC));
    }

    @Test
    void shouldCreateAndRegisterProcessStart() {
        when(repository.saveAndFlush(any())).thenAnswer(i -> i.getArgument(0));

        var result = testee.create(INPUT, null);

        assertThat(result.created()).isTrue();
        assertThat(result.workItem().getStatus()).isEqualTo(WorkItemStatus.ACCEPTED);
        verify(events).publishEvent(any(WorkItemAcceptedEvent.class));
        verify(events).publishEvent(any(WorkItemStatusChangedEvent.class));
    }

    @Test
    void shouldReplayForSameKeyAndPayload() {
        var existing = new WorkItem(UUID.randomUUID(), INPUT, "k", NOW);
        when(repository.findByIdempotencyKey("k")).thenReturn(Optional.of(existing));

        var result = testee.create(INPUT, " k ");

        assertThat(result.created()).isFalse();
        assertThat(result.workItem()).isSameAs(existing);
        verify(repository, never()).saveAndFlush(any());
    }

    @Test
    void shouldRejectSameKeyWithDifferentPayload() {
        when(repository.findByIdempotencyKey("k")).thenReturn(Optional.of(new WorkItem(UUID.randomUUID(), INPUT, "k", NOW)));

        assertThatThrownBy(() -> testee.create(new NewWorkItem("Other", "D", List.of("A")), "k"))
                .isInstanceOf(IdempotencyConflictException.class);
    }

    @Test
    void startProcessingShouldBeIdempotentForTheSameProcessInstance() {
        var workItem = new WorkItem(UUID.randomUUID(), INPUT, null, NOW);
        when(repository.findById(workItem.getId())).thenReturn(Optional.of(workItem));

        testee.startProcessing(workItem.getId(), 7L);
        testee.startProcessing(workItem.getId(), 7L);

        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.PROCESSING);
        assertThatThrownBy(() -> testee.startProcessing(workItem.getId(), 8L))
                .isInstanceOf(WorkItemNotProcessableException.class);
    }

    @Test
    void finishShouldBeIdempotentAndProtectAgainstForeignInstances() {
        var workItem = new WorkItem(UUID.randomUUID(), INPUT, null, NOW);
        workItem.startProcessing(7L, NOW);
        when(repository.findById(workItem.getId())).thenReturn(Optional.of(workItem));
        var completed = new WorkItemResult(WorkItemStatus.COMPLETED, "APPROVED", "ok", null, null);

        testee.finish(workItem.getId(), 7L, completed);
        testee.finish(workItem.getId(), 7L, completed);

        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.COMPLETED);
        assertThatThrownBy(() -> testee.finish(workItem.getId(), 8L, completed))
                .isInstanceOf(WorkItemNotProcessableException.class);
        assertThatThrownBy(() -> testee.finish(workItem.getId(), 7L,
                new WorkItemResult(WorkItemStatus.REJECTED, "REJECTED", "no", null, null)))
                .isInstanceOf(WorkItemNotProcessableException.class);
    }
}
