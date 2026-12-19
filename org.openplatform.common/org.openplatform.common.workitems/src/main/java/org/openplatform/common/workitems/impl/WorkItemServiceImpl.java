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

import org.openplatform.common.workitems.IdempotencyConflictException;
import org.openplatform.common.workitems.NewWorkItem;
import org.openplatform.common.workitems.WorkItem;
import org.openplatform.common.workitems.WorkItemNotFoundException;
import org.openplatform.common.workitems.WorkItemNotProcessableException;
import org.openplatform.common.workitems.WorkItemResult;
import org.openplatform.common.workitems.WorkItemService;
import org.openplatform.common.workitems.WorkItemStatus;
import org.openplatform.common.workitems.events.WorkItemStatusChangedEvent;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.Clock;
import java.util.UUID;

@Service
class WorkItemServiceImpl implements WorkItemService {

    private static final Logger LOGGER = LoggerFactory.getLogger(WorkItemServiceImpl.class);
    private final WorkItemRepository repository;
    private final ApplicationEventPublisher eventPublisher;
    private final TransactionTemplate tx;
    private final Clock clock;

    WorkItemServiceImpl(WorkItemRepository repository, ApplicationEventPublisher eventPublisher,
                        PlatformTransactionManager transactionManager, Clock clock) {
        this.repository = repository;
        this.eventPublisher = eventPublisher;
        this.tx = new TransactionTemplate(transactionManager);
        this.clock = clock;
    }

    @Override
    public CreationResult create(NewWorkItem input, String idempotencyKey) {
        var key = normalize(idempotencyKey);
        if (key != null) {
            var existing = tx.execute(s -> repository.findByIdempotencyKey(key).orElse(null));
            if (existing != null) {
                return replay(existing, input, key);
            }
        }
        try {
            var created = tx.execute(s -> {
                var now = clock.instant();
                var workItem = repository.saveAndFlush(new WorkItem(UUID.randomUUID(), input, key, now));
                eventPublisher.publishEvent(new WorkItemStatusChangedEvent(workItem.getId(), null, workItem.getStatus(), now));
                eventPublisher.publishEvent(new WorkItemAcceptedEvent(workItem.getId()));
                return workItem;
            });
            LOGGER.info("WorkItem [{}] accepted", created.getId());
            return new CreationResult(created, true);
        } catch (DataIntegrityViolationException e) {
            if (key == null) {
                throw e;
            }
            // Concurrent request with the same idempotency key won the race
            var existing = tx.execute(s -> repository.findByIdempotencyKey(key).orElseThrow(() -> e));
            return replay(existing, input, key);
        }
    }

    private static CreationResult replay(WorkItem existing, NewWorkItem input, String key) {
        if (!existing.getRequestHash().equals(input.fingerprint())) {
            throw new IdempotencyConflictException(key);
        }
        LOGGER.debug("Idempotent replay of WorkItem [{}] for key [{}]", existing.getId(), key);
        return new CreationResult(existing, false);
    }

    @Override
    public WorkItem findById(UUID id) {
        return tx.execute(s -> repository.findById(id).orElseThrow(() -> new WorkItemNotFoundException(id)));
    }

    @Override
    public WorkItem startProcessing(UUID id, long processInstanceKey) {
        return tx.execute(s -> {
            var workItem = repository.findById(id).orElseThrow(() -> new WorkItemNotFoundException(id));
            if (workItem.getStatus() == WorkItemStatus.PROCESSING && workItem.isBoundTo(processInstanceKey)) {
                LOGGER.debug("WorkItem [{}] is already processed by [{}], ignoring duplicate", id, processInstanceKey);
                return workItem;
            }
            if (workItem.getStatus() != WorkItemStatus.ACCEPTED) {
                throw new WorkItemNotProcessableException(
                        "WorkItem [%s] in status %s cannot be processed by process instance [%d]"
                                .formatted(id, workItem.getStatus(), processInstanceKey));
            }
            var previous = workItem.getStatus();
            var now = clock.instant();
            workItem.startProcessing(processInstanceKey, now);
            eventPublisher.publishEvent(new WorkItemStatusChangedEvent(id, previous, workItem.getStatus(), now));
            LOGGER.info("WorkItem [{}] is processed by process instance [{}]", id, processInstanceKey);
            return workItem;
        });
    }

    @Override
    public WorkItem finish(UUID id, long processInstanceKey, WorkItemResult result) {
        return tx.execute(s -> {
            var workItem = repository.findById(id).orElseThrow(() -> new WorkItemNotFoundException(id));
            if (!workItem.isBoundTo(processInstanceKey)) {
                throw new WorkItemNotProcessableException(
                        "WorkItem [%s] is not processed by process instance [%d]".formatted(id, processInstanceKey));
            }
            if (workItem.getStatus().isTerminal()) {
                if (workItem.getStatus() == result.status()) {
                    LOGGER.debug("WorkItem [{}] is already finished with {}, ignoring duplicate", id, result.status());
                    return workItem;
                }
                throw new WorkItemNotProcessableException(
                        "WorkItem [%s] is already finished with %s".formatted(id, workItem.getStatus()));
            }
            var previous = workItem.getStatus();
            var now = clock.instant();
            workItem.finish(result, now);
            eventPublisher.publishEvent(new WorkItemStatusChangedEvent(id, previous, workItem.getStatus(), now));
            LOGGER.info("WorkItem [{}] finished with status {}", id, workItem.getStatus());
            return workItem;
        });
    }

    private static String normalize(String idempotencyKey) {
        return idempotencyKey == null || idempotencyKey.isBlank() ? null : idempotencyKey.strip();
    }
}
