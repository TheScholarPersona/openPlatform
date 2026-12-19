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
package org.openplatform.app;

import io.camunda.client.CamundaClient;
import io.camunda.process.test.api.CamundaProcessTestContext;
import io.camunda.process.test.api.CamundaSpringProcessTest;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.openplatform.common.workitems.spi.ProcessStartPublisher;
import org.openplatform.common.workitems.spi.ProcessStartRequest;
import org.springframework.amqp.core.AmqpAdmin;
import org.springframework.amqp.core.Binding;
import org.springframework.amqp.core.BindingBuilder;
import org.springframework.amqp.core.Queue;
import org.springframework.amqp.core.TopicExchange;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.rabbitmq.RabbitMQContainer;
import tools.jackson.databind.json.JsonMapper;

import java.time.Duration;
import java.time.Instant;
import java.sql.Timestamp;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static io.camunda.process.test.api.CamundaAssert.assertThatProcessInstance;
import static io.camunda.process.test.api.CamundaAssert.assertThatUserTask;
import static io.camunda.process.test.api.assertions.ProcessInstanceSelectors.byKey;
import static io.camunda.process.test.api.assertions.UserTaskSelectors.byElementId;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.awaitility.Awaitility.await;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doCallRealMethod;
import static org.mockito.Mockito.doThrow;

/**
 * End-to-end test of the first business process: REST API, PostgreSQL (Flyway), transactional outbox, Camunda 8
 * (real engine in a container, started by Camunda Process Test), job workers, DMN, user task, timer and RabbitMQ events.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT, properties = {
        "openplatform.work-items.process-start.poll-interval=1s",
        "openplatform.work-items.process-start.initial-backoff=1s",
        "openplatform.camunda.review-timeout=PT1H",
        "openplatform.work-items.events.amqp.enabled=true"
})
@CamundaSpringProcessTest
@Testcontainers
class WorkItemProcessIT {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17.7-alpine");

    @Container
    @ServiceConnection
    static final RabbitMQContainer RABBIT = new RabbitMQContainer("rabbitmq:4.2-management-alpine");

    private static final Duration TIMEOUT = Duration.ofSeconds(30);
    private static final String EVENTS_QUEUE = "it.work-item-events";
    private static final JsonMapper JSON = JsonMapper.builder().build();

    @LocalServerPort
    int port;
    @Autowired
    CamundaClient camundaClient;
    @Autowired
    CamundaProcessTestContext processTestContext;
    @Autowired
    JdbcTemplate jdbcTemplate;
    @Autowired
    RabbitTemplate rabbitTemplate;
    @Autowired
    AmqpAdmin amqpAdmin;
    @Autowired
    TopicExchange workItemExchange;
    @MockitoSpyBean
    ProcessStartPublisher processStartPublisher;

    RestClient rest;

    @BeforeEach
    void setUp() {
        rest = RestClient.builder().baseUrl("http://localhost:" + port).build();
        var queue = new Queue(EVENTS_QUEUE, false, false, false);
        amqpAdmin.declareQueue(queue);
        amqpAdmin.declareBinding(BindingBuilder.bind(queue).to(workItemExchange).with("work-item.status-changed.#"));
        amqpAdmin.purgeQueue(EVENTS_QUEUE, false);
    }

    @Test
    void shouldProcessExampleOrderToCompletion() {
        var created = create(null, exampleOrder());
        assertThat(created.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertThat(created.getHeaders().getLocation()).isNotNull();
        var id = UUID.fromString((String) created.getBody().get("id"));
        assertThat(created.getBody().get("status")).isIn("ACCEPTED", "PROCESSING");

        var finished = awaitStatus(id, "COMPLETED");

        var result = map(finished.get("result"));
        assertThat(result.get("decision")).isEqualTo("APPROVED");
        assertThat(map(result.get("validation")).get("valid")).isEqualTo(true);
        assertThat(list(map(result.get("specification")).get("acceptanceTests"))).hasSize(2);
        assertThat(finished.get("completedAt")).isNotNull();
        var process = map(finished.get("process"));
        assertThat(process.get("processDefinitionId")).isEqualTo("openplatform-work-item-processing");
        var processInstanceKey = Long.parseLong((String) process.get("processInstanceKey"));

        assertThatProcessInstance(byKey(processInstanceKey))
                .isCompleted()
                .hasCompletedElementsInOrder("StartEvent_WorkItemSubmitted", "Task_StartProcessing",
                        "Task_GenerateSpecification", "Task_ValidateSpecification", "Task_EvaluateSpecification",
                        "Task_StoreResult", "EndEvent_Processed")
                .hasVariable("evaluation", "APPROVED");

        // Persistence: the result is stored in PostgreSQL
        var row = jdbcTemplate.queryForMap("SELECT status, result_decision, result_specification::text AS spec "
                + "FROM work_item WHERE id = ?", id);
        assertThat(row.get("status")).isEqualTo("COMPLETED");
        assertThat(row.get("result_decision")).isEqualTo("APPROVED");
        assertThat((String) row.get("spec")).contains("Kontaktformular");

        // Events: all status changes were propagated to RabbitMQ
        assertThat(receivedStatuses(id, 3)).containsExactly("ACCEPTED", "PROCESSING", "COMPLETED");
    }

    @Test
    void shouldRejectOrderWithoutAcceptanceCriteria() {
        var id = idOf(create(null, Map.of("title", "Unklarer Auftrag",
                "description", "Erstelle eine Website mit Kontaktformular.")));

        var finished = awaitStatus(id, "REJECTED");

        var result = map(finished.get("result"));
        assertThat(result.get("decision")).isEqualTo("REJECTED");
        assertThat(String.valueOf(result.get("validation"))).contains("SPEC_NO_ACCEPTANCE_CRITERIA");
    }

    @Test
    void shouldCompleteAfterManualApproval() {
        var id = idOf(create(null, vagueOrder()));
        var processInstanceKey = awaitProcessInstanceKey(id);

        assertThatUserTask(byElementId("Task_ReviewSpecification")).isCreated();
        assertThat(get(id).get("status")).isEqualTo("PROCESSING");
        processTestContext.completeUserTask(byElementId("Task_ReviewSpecification"), Map.of("reviewApproved", true));

        var finished = awaitStatus(id, "COMPLETED");
        assertThat(map(finished.get("result")).get("decision")).isEqualTo("REVIEW");
        assertThat(map(finished.get("result")).get("summary")).asString().contains("manual review");
        assertThatProcessInstance(byKey(processInstanceKey)).isCompleted()
                .hasCompletedElements("Task_ReviewSpecification");
    }

    @Test
    void shouldRejectWhenReviewTimesOut() {
        var id = idOf(create(null, vagueOrder()));
        var processInstanceKey = awaitProcessInstanceKey(id);
        assertThatUserTask(byElementId("Task_ReviewSpecification")).isCreated();

        processTestContext.increaseTime(Duration.ofHours(2));

        var finished = awaitStatus(id, "REJECTED");
        assertThat(map(finished.get("result")).get("summary")).asString().contains("not completed in time");
        assertThatProcessInstance(byKey(processInstanceKey)).isCompleted()
                .hasCompletedElements("Boundary_ReviewTimeout");
    }

    @Test
    void shouldCreateIdempotentlyWithIdempotencyKey() {
        var key = "it-" + UUID.randomUUID();
        var first = create(key, exampleOrder());
        var replay = create(key, exampleOrder());

        assertThat(first.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertThat(replay.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(replay.getHeaders().getFirst("Idempotent-Replayed")).isEqualTo("true");
        assertThat(replay.getBody().get("id")).isEqualTo(first.getBody().get("id"));
        assertThat(jdbcTemplate.queryForObject("SELECT count(*) FROM work_item WHERE idempotency_key = ?",
                Integer.class, key)).isEqualTo(1);

        var other = new java.util.HashMap<>(exampleOrder());
        other.put("title", "Anderer Auftrag");
        assertThatThrownBy(() -> create(key, other))
                .isInstanceOfSatisfying(HttpClientErrorException.class, e -> {
                    assertThat(e.getStatusCode()).isEqualTo(HttpStatus.CONFLICT);
                    assertThat(e.getResponseBodyAsString()).contains("IDEMPOTENCY_KEY_REUSED");
                });
        awaitStatus(idOf(first), "COMPLETED");
    }

    @Test
    void shouldIgnoreDuplicateProcessStarts() {
        var id = idOf(create(null, exampleOrder()));
        var finished = awaitStatus(id, "COMPLETED");
        var processInstanceKey = Long.parseLong((String) map(finished.get("process")).get("processInstanceKey"));

        // 1. Re-publishing with the same message id is rejected by the engine and treated as success
        processStartPublisher.publish(new ProcessStartRequest(id, "x", "y", List.of()));

        // 2. A second process instance (e.g. after the message TTL expired) is discarded without side effects
        camundaClient.newPublishMessageCommand().messageName("openplatform.work-item.submitted")
                .correlationKey(id.toString()).messageId(UUID.randomUUID().toString())
                .variables(Map.of("workItemId", id.toString(), "title", "x", "description", "y"))
                .send().join();

        await().atMost(TIMEOUT).untilAsserted(() -> assertThat(camundaClient.newProcessInstanceSearchRequest()
                .filter(f -> f.processDefinitionId("openplatform-work-item-processing"))
                .send().join().items())
                .anySatisfy(pi -> assertThat(pi.getProcessInstanceKey()).isNotEqualTo(processInstanceKey)));
        var duplicateKey = camundaClient.newProcessInstanceSearchRequest()
                .filter(f -> f.processDefinitionId("openplatform-work-item-processing"))
                .send().join().items().stream()
                .filter(pi -> pi.getProcessInstanceKey() != processInstanceKey)
                .findFirst().orElseThrow().getProcessInstanceKey();
        assertThatProcessInstance(byKey(duplicateKey)).isCompleted()
                .hasCompletedElements("EndEvent_Discarded")
                .hasNotActivatedElements("Task_GenerateSpecification");

        var after = get(id);
        assertThat(after.get("status")).isEqualTo("COMPLETED");
        assertThat(map(after.get("process")).get("processInstanceKey")).isEqualTo(String.valueOf(processInstanceKey));
    }

    @Test
    void shouldRetryProcessStartWhenEngineIsUnavailable() {
        doThrow(new IllegalStateException("simulated outage of the process engine"))
                .doCallRealMethod()
                .when(processStartPublisher).publish(any());

        var id = idOf(create(null, exampleOrder()));

        var finished = awaitStatus(id, "COMPLETED");
        assertThat(map(finished.get("process")).get("startAttempts")).isEqualTo(1);
    }

    @Test
    void shouldRecoverPendingStartAfterCrashBetweenCommitAndProcessStart() {
        // State after a crash: the WorkItem is committed, but the process start was never published
        var id = UUID.randomUUID();
        var now = Timestamp.from(Instant.now());
        jdbcTemplate.update("""
                INSERT INTO work_item (id, version, title, description, status, request_hash, start_attempts,
                                       next_start_attempt_at, created_at, updated_at)
                VALUES (?, 0, 'Nach Absturz', 'Erstelle eine Website mit Kontaktformular.', 'ACCEPTED', ?, 0, ?, ?, ?)
                """, id, "0".repeat(64), now, now, now);
        jdbcTemplate.update("INSERT INTO work_item_acceptance_criterion (work_item_id, position, criterion) VALUES (?, 0, ?)",
                id, "Die Startseite ist erreichbar.");

        var finished = awaitStatus(id, "COMPLETED");
        assertThat(map(finished.get("result")).get("decision")).isEqualTo("APPROVED");
    }

    @Test
    void shouldAnswerWithProblemDetails() {
        assertThatThrownBy(() -> get(UUID.randomUUID()))
                .isInstanceOfSatisfying(HttpClientErrorException.class, e -> {
                    assertThat(e.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND);
                    assertThat(e.getResponseBodyAsString()).contains("WORK_ITEM_NOT_FOUND");
                });
        assertThatThrownBy(() -> create(null, Map.of("title", "", "description", "x")))
                .isInstanceOfSatisfying(HttpClientErrorException.class,
                        e -> assertThat(e.getStatusCode()).isEqualTo(HttpStatus.BAD_REQUEST));
    }

    // --- helpers ---

    private static Map<String, Object> exampleOrder() {
        return Map.of(
                "title", "Projektwebsite erstellen",
                "description", "Erstelle eine Website mit Kontaktformular.",
                "acceptanceCriteria", List.of("Die Startseite ist erreichbar.", "Das Kontaktformular prüft Pflichtfelder."));
    }

    private static Map<String, Object> vagueOrder() {
        return Map.of(
                "title", "Moderne Website",
                "description", "Erstelle eine moderne Website mit Kontaktformular.",
                "acceptanceCriteria", List.of("Die Startseite lädt schnell."));
    }

    private ResponseEntity<Map<String, Object>> create(String idempotencyKey, Map<String, Object> body) {
        var request = rest.post().uri("/api/v1/work-items").contentType(MediaType.APPLICATION_JSON).body(body);
        if (idempotencyKey != null) {
            request = request.header("Idempotency-Key", idempotencyKey);
        }
        return request.retrieve().toEntity(new ParameterizedTypeReference<>() {
        });
    }

    private Map<String, Object> get(UUID id) {
        return rest.get().uri("/api/v1/work-items/{id}", id).retrieve().body(new ParameterizedTypeReference<>() {
        });
    }

    private Map<String, Object> awaitStatus(UUID id, String status) {
        await().atMost(TIMEOUT).pollInterval(Duration.ofMillis(250))
                .untilAsserted(() -> assertThat(get(id).get("status")).isEqualTo(status));
        return get(id);
    }

    private long awaitProcessInstanceKey(UUID id) {
        await().atMost(TIMEOUT).until(() -> map(get(id).get("process")).get("processInstanceKey") != null);
        return Long.parseLong((String) map(get(id).get("process")).get("processInstanceKey"));
    }

    private List<String> receivedStatuses(UUID id, int expected) {
        var statuses = new ArrayList<String>();
        await().atMost(TIMEOUT).until(() -> {
            var message = rabbitTemplate.receive(EVENTS_QUEUE, 500);
            if (message != null) {
                assertThat(message.getMessageProperties().getHeaders().get("__TypeId__"))
                        .isEqualTo("openplatform.work-item.status-changed");
                var event = JSON.readTree(message.getBody());
                if (id.toString().equals(event.get("workItemId").asString())) {
                    statuses.add(event.get("status").asString());
                }
            }
            return statuses.size() >= expected;
        });
        return statuses;
    }

    private static UUID idOf(ResponseEntity<Map<String, Object>> response) {
        return UUID.fromString((String) response.getBody().get("id"));
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> map(Object value) {
        return (Map<String, Object>) value;
    }

    @SuppressWarnings("unchecked")
    private static List<Object> list(Object value) {
        return (List<Object>) value;
    }
}
