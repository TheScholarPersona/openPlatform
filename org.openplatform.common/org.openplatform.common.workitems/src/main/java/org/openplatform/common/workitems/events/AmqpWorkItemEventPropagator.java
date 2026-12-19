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
package org.openplatform.common.workitems.events;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpException;
import org.springframework.amqp.core.AmqpTemplate;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;

import java.util.Locale;

/**
 * Forwards committed {@link WorkItemStatusChangedEvent}s to a RabbitMQ topic exchange with the routing key
 * {@code work-item.status-changed.<status>}.
 * <p>
 * Delivery guarantee in version 0.1: at-most-once (notification). Business state is never derived from these
 * messages; a transactional event outbox is planned (see docs/roadmap.md).
 */
class AmqpWorkItemEventPropagator {

    private static final Logger LOGGER = LoggerFactory.getLogger(AmqpWorkItemEventPropagator.class);
    static final String ROUTING_KEY_PREFIX = "work-item.status-changed.";
    private final AmqpTemplate amqpTemplate;
    private final String exchangeName;

    AmqpWorkItemEventPropagator(AmqpTemplate amqpTemplate, String exchangeName) {
        this.amqpTemplate = amqpTemplate;
        this.exchangeName = exchangeName;
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT, fallbackExecution = true)
    public void onStatusChanged(WorkItemStatusChangedEvent event) {
        var routingKey = ROUTING_KEY_PREFIX + event.status().name().toLowerCase(Locale.ROOT);
        try {
            amqpTemplate.convertAndSend(exchangeName, routingKey, event);
        } catch (AmqpException e) {
            LOGGER.warn("Could not publish event for WorkItem [{}] with routing key [{}]: {}",
                    event.workItemId(), routingKey, e.getMessage());
        }
    }
}
