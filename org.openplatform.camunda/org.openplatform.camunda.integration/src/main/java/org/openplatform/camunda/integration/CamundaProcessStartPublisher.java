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

import io.camunda.client.CamundaClient;
import io.camunda.client.api.command.ClientHttpException;
import io.camunda.client.api.command.ClientStatusException;
import io.grpc.Status;
import org.openplatform.common.workitems.spi.ProcessStartPublisher;
import org.openplatform.common.workitems.spi.ProcessStartRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.concurrent.CompletionException;
import java.util.concurrent.TimeUnit;

/**
 * Starts the work item process by publishing the message {@value ProcessConstants#MESSAGE_WORK_ITEM_SUBMITTED}.
 * <p>
 * Idempotency (ADR-0007):
 * <ul>
 *     <li>the WorkItem id is the <b>message id</b>: within the time to live the engine rejects a second message with
 *     the same id</li>
 *     <li>the WorkItem id is the <b>correlation key</b>: for a message start event the engine creates at most one
 *     active process instance per correlation key</li>
 *     <li>the first service task binds the WorkItem to exactly one process instance; any further instance ends
 *     without side effects</li>
 * </ul>
 */
@Component
class CamundaProcessStartPublisher implements ProcessStartPublisher {

    private static final Logger LOGGER = LoggerFactory.getLogger(CamundaProcessStartPublisher.class);
    private final CamundaClient client;
    private final CamundaIntegrationProperties properties;

    CamundaProcessStartPublisher(CamundaClient client, CamundaIntegrationProperties properties) {
        this.client = client;
        this.properties = properties;
    }

    @Override
    public String publish(ProcessStartRequest request) {
        var id = request.workItemId().toString();
        var variables = new LinkedHashMap<String, Object>();
        variables.put(ProcessConstants.VAR_WORK_ITEM_ID, id);
        variables.put(ProcessConstants.VAR_TITLE, request.title());
        variables.put(ProcessConstants.VAR_DESCRIPTION, request.description());
        variables.put(ProcessConstants.VAR_ACCEPTANCE_CRITERIA, request.acceptanceCriteria());
        try {
            var response = client.newPublishMessageCommand()
                    .messageName(ProcessConstants.MESSAGE_WORK_ITEM_SUBMITTED)
                    .correlationKey(id)
                    .messageId(id)
                    .timeToLive(properties.messageTimeToLive())
                    .variables(variables)
                    .requestTimeout(properties.requestTimeout())
                    .send()
                    .get(properties.requestTimeout().toMillis() + 1000, TimeUnit.MILLISECONDS);
            LOGGER.debug("Published start message for WorkItem [{}] with key [{}]", id, response.getMessageKey());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while publishing the start message of WorkItem " + id, e);
        } catch (Exception e) {
            if (isDuplicate(e)) {
                LOGGER.info("Start message for WorkItem [{}] was already published, ignoring duplicate", id);
            } else {
                throw new IllegalStateException("Publishing the start message of WorkItem %s failed: %s"
                        .formatted(id, rootMessage(e)), e);
            }
        }
        return ProcessConstants.PROCESS_ID;
    }

    static boolean isDuplicate(Throwable e) {
        var cause = e;
        while (cause != null) {
            if (cause instanceof ClientStatusException cse && cse.getStatusCode() == Status.Code.ALREADY_EXISTS) {
                return true;
            }
            if (cause instanceof ClientHttpException che && che.code() == 409) {
                return true;
            }
            cause = cause.getCause() == cause ? null : cause.getCause();
        }
        return false;
    }

    private static String rootMessage(Throwable e) {
        var cause = e instanceof CompletionException && e.getCause() != null ? e.getCause() : e;
        while (cause.getCause() != null && cause.getCause() != cause) {
            cause = cause.getCause();
        }
        return cause.getClass().getSimpleName() + ": " + cause.getMessage();
    }
}
