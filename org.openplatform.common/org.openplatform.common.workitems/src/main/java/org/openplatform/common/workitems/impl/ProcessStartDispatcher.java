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

import org.openplatform.common.workitems.WorkItem;
import org.openplatform.common.workitems.WorkItemStatus;
import org.openplatform.common.workitems.events.WorkItemStatusChangedEvent;
import org.openplatform.common.workitems.spi.ProcessStartPublisher;
import org.openplatform.common.workitems.spi.ProcessStartRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.scheduling.annotation.Async;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.Clock;
import java.time.Duration;
import java.util.UUID;

/**
 * Transactional outbox for the process start (ADR-0007).
 * <p>
 * A WorkItem and its pending process start are stored in one database transaction. Afterwards the start is published
 * immediately (after commit) and, as safety net, by a poller that picks up all pending starts, e.g. after a crash
 * between commit and publishing or while the process engine is unavailable. Publishing is idempotent
 * ({@link ProcessStartPublisher}), so a duplicate publish caused by a crash after publishing is harmless.
 */
@Component
class ProcessStartDispatcher {

    private static final Logger LOGGER = LoggerFactory.getLogger(ProcessStartDispatcher.class);
    private final WorkItemRepository repository;
    private final ProcessStartPublisher publisher;
    private final ApplicationEventPublisher eventPublisher;
    private final WorkItemsProperties.ProcessStart properties;
    private final TransactionTemplate tx;
    private final Clock clock;

    ProcessStartDispatcher(WorkItemRepository repository, ProcessStartPublisher publisher,
                           ApplicationEventPublisher eventPublisher, WorkItemsProperties properties,
                           PlatformTransactionManager transactionManager, Clock clock) {
        this.repository = repository;
        this.publisher = publisher;
        this.eventPublisher = eventPublisher;
        this.properties = properties.processStart();
        this.tx = new TransactionTemplate(transactionManager);
        this.clock = clock;
    }

    /**
     * Publish the start of a freshly accepted WorkItem right after the creating transaction committed.
     */
    @Async
    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void onAccepted(WorkItemAcceptedEvent event) {
        dispatch(event.workItemId());
    }

    /**
     * Safety net: publish all pending and due process starts.
     */
    @Scheduled(fixedDelayString = "${openplatform.work-items.process-start.poll-interval:5s}",
            initialDelayString = "${openplatform.work-items.process-start.poll-interval:5s}")
    public void dispatchPending() {
        int published;
        do {
            published = dispatchBatch();
        } while (published >= properties.batchSize());
    }

    /**
     * Publish one batch of due process starts.
     *
     * @return The number of processed WorkItems
     */
    int dispatchBatch() {
        var processed = tx.execute(s -> {
            var ids = repository.lockDueForStart(clock.instant(), properties.batchSize());
            ids.forEach(this::publishLocked);
            return ids.size();
        });
        return processed == null ? 0 : processed;
    }

    /**
     * Publish the start of one WorkItem if it is still pending and not locked by another dispatcher.
     *
     * @param workItemId The WorkItem identifier
     */
    void dispatch(UUID workItemId) {
        try {
            tx.executeWithoutResult(s -> repository.lockPendingStart(workItemId).ifPresent(this::publishLocked));
        } catch (RuntimeException e) {
            LOGGER.warn("Dispatching the process start of WorkItem [{}] failed, the poller will retry: {}",
                    workItemId, e.getMessage());
        }
    }

    private void publishLocked(UUID workItemId) {
        var workItem = repository.findById(workItemId).orElseThrow();
        var now = clock.instant();
        try {
            var processId = publisher.publish(new ProcessStartRequest(workItem.getId(), workItem.getTitle(),
                    workItem.getDescription(), workItem.getAcceptanceCriteria()));
            workItem.markStartPublished(processId, now);
            LOGGER.info("Process start of WorkItem [{}] published (process [{}])", workItemId, processId);
        } catch (RuntimeException e) {
            handleFailure(workItem, e);
        }
    }

    private void handleFailure(WorkItem workItem, RuntimeException e) {
        var now = clock.instant();
        var attempts = workItem.getStartAttempts() + 1;
        var message = e.getClass().getSimpleName() + ": " + e.getMessage();
        if (attempts >= properties.maxAttempts()) {
            workItem.recordStartFailure(message, null, now);
            workItem.fail("Process could not be started after %d attempts: %s".formatted(attempts, message), now);
            eventPublisher.publishEvent(new WorkItemStatusChangedEvent(workItem.getId(), WorkItemStatus.ACCEPTED,
                    WorkItemStatus.FAILED, now));
            LOGGER.error("Process start of WorkItem [{}] finally failed after {} attempts", workItem.getId(), attempts, e);
            return;
        }
        var next = now.plus(backoff(attempts));
        workItem.recordStartFailure(message, next, now);
        LOGGER.warn("Process start of WorkItem [{}] failed (attempt {}), retry at {}: {}",
                workItem.getId(), attempts, next, message);
    }

    Duration backoff(int attempts) {
        var factor = 1L << Math.min(attempts - 1, 20);
        var delay = properties.initialBackoff().multipliedBy(factor);
        return delay.compareTo(properties.maxBackoff()) > 0 ? properties.maxBackoff() : delay;
    }
}
