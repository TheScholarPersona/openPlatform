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
package org.openplatform.common.workitems;

import jakarta.persistence.CollectionTable;
import jakarta.persistence.Column;
import jakarta.persistence.ElementCollection;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.OrderColumn;
import jakarta.persistence.Table;
import jakarta.persistence.Version;
import org.hibernate.annotations.ColumnTransformer;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.UUID;

/**
 * A WorkItem is a development order. It is the first business object of OpenPlatform.
 * <p>
 * State changes are only possible through the domain methods, which enforce the allowed transitions of
 * {@link WorkItemStatus}. The outbox fields ({@code startPublishedAt}, {@code startAttempts}, ...) track the reliable
 * start of the process (ADR-0007).
 */
@Entity
@Table(name = "work_item")
public class WorkItem {

    @Id
    private UUID id;

    @Version
    private long version;

    @Column(nullable = false, length = 200)
    private String title;

    @Column(nullable = false, columnDefinition = "text")
    private String description;

    @ElementCollection(fetch = FetchType.EAGER)
    @CollectionTable(name = "work_item_acceptance_criterion", joinColumns = @JoinColumn(name = "work_item_id"))
    @OrderColumn(name = "position")
    @Column(name = "criterion", nullable = false, length = 1000)
    private List<String> acceptanceCriteria = new ArrayList<>();

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private WorkItemStatus status;

    @Column(name = "idempotency_key", length = 100, unique = true, updatable = false)
    private String idempotencyKey;

    @Column(name = "request_hash", nullable = false, length = 64, updatable = false)
    private String requestHash;

    @Column(name = "process_definition_id", length = 100)
    private String processDefinitionId;

    @Column(name = "process_instance_key")
    private Long processInstanceKey;

    @Column(name = "start_published_at")
    private Instant startPublishedAt;

    @Column(name = "start_attempts", nullable = false)
    private int startAttempts;

    @Column(name = "next_start_attempt_at")
    private Instant nextStartAttemptAt;

    @Column(name = "last_start_error", columnDefinition = "text")
    private String lastStartError;

    @Column(name = "result_decision", length = 20)
    private String resultDecision;

    @Column(name = "result_summary", columnDefinition = "text")
    private String resultSummary;

    @Column(name = "result_specification", columnDefinition = "jsonb")
    @ColumnTransformer(write = "?::jsonb")
    private String resultSpecification;

    @Column(name = "result_validation", columnDefinition = "jsonb")
    @ColumnTransformer(write = "?::jsonb")
    private String resultValidation;

    @Column(name = "failure_reason", columnDefinition = "text")
    private String failureReason;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    @Column(name = "completed_at")
    private Instant completedAt;

    /** Required by JPA. */
    protected WorkItem() {
    }

    /**
     * Create a new accepted WorkItem.
     *
     * @param id The identifier
     * @param input The input data
     * @param idempotencyKey An optional idempotency key of the client
     * @param now Current time
     */
    public WorkItem(UUID id, NewWorkItem input, String idempotencyKey, Instant now) {
        this.id = Objects.requireNonNull(id, "id");
        this.title = input.title().strip();
        this.description = input.description().strip();
        this.acceptanceCriteria = new ArrayList<>(input.acceptanceCriteria().stream().map(String::strip).toList());
        this.idempotencyKey = idempotencyKey;
        this.requestHash = input.fingerprint();
        this.status = WorkItemStatus.ACCEPTED;
        this.createdAt = now;
        this.updatedAt = now;
        this.nextStartAttemptAt = now;
    }

    /**
     * Mark that the process start was published to the process engine.
     *
     * @param processDefinitionId The BPMN process id
     * @param now Current time
     */
    public void markStartPublished(String processDefinitionId, Instant now) {
        this.processDefinitionId = processDefinitionId;
        this.startPublishedAt = now;
        this.nextStartAttemptAt = null;
        this.lastStartError = null;
        this.updatedAt = now;
    }

    /**
     * Record a failed attempt to start the process.
     *
     * @param error The error message
     * @param nextAttemptAt When to try again
     * @param now Current time
     */
    public void recordStartFailure(String error, Instant nextAttemptAt, Instant now) {
        this.startAttempts++;
        this.lastStartError = error;
        this.nextStartAttemptAt = nextAttemptAt;
        this.updatedAt = now;
    }

    /**
     * Transition to {@link WorkItemStatus#PROCESSING} and bind this WorkItem to a process instance.
     *
     * @param processInstanceKey The key of the process instance
     * @param now Current time
     */
    public void startProcessing(long processInstanceKey, Instant now) {
        transitionTo(WorkItemStatus.PROCESSING, now);
        this.processInstanceKey = processInstanceKey;
        if (this.startPublishedAt == null) {
            this.startPublishedAt = now;
        }
    }

    /**
     * Store the final result and transition to the final status of the result.
     *
     * @param result The result
     * @param now Current time
     */
    public void finish(WorkItemResult result, Instant now) {
        transitionTo(result.status(), now);
        this.resultDecision = result.decision();
        this.resultSummary = result.summary();
        this.resultSpecification = result.specificationJson();
        this.resultValidation = result.validationJson();
        if (result.status() == WorkItemStatus.FAILED) {
            this.failureReason = result.summary();
        }
        this.completedAt = now;
    }

    /**
     * Transition to {@link WorkItemStatus#FAILED}.
     *
     * @param reason The failure reason
     * @param now Current time
     */
    public void fail(String reason, Instant now) {
        transitionTo(WorkItemStatus.FAILED, now);
        this.failureReason = reason;
        this.completedAt = now;
    }

    /**
     * @param processInstanceKey A process instance key
     * @return {@literal true} if this WorkItem is bound to the given process instance
     */
    public boolean isBoundTo(long processInstanceKey) {
        return this.processInstanceKey != null && this.processInstanceKey == processInstanceKey;
    }

    private void transitionTo(WorkItemStatus target, Instant now) {
        if (!status.canTransitionTo(target)) {
            throw new WorkItemNotProcessableException(
                    "WorkItem [%s] cannot change from %s to %s".formatted(id, status, target));
        }
        this.status = target;
        this.updatedAt = now;
    }

    public UUID getId() {
        return id;
    }

    public long getVersion() {
        return version;
    }

    public String getTitle() {
        return title;
    }

    public String getDescription() {
        return description;
    }

    public List<String> getAcceptanceCriteria() {
        return List.copyOf(acceptanceCriteria);
    }

    public WorkItemStatus getStatus() {
        return status;
    }

    public Optional<String> getIdempotencyKey() {
        return Optional.ofNullable(idempotencyKey);
    }

    public String getRequestHash() {
        return requestHash;
    }

    public Optional<String> getProcessDefinitionId() {
        return Optional.ofNullable(processDefinitionId);
    }

    public Optional<Long> getProcessInstanceKey() {
        return Optional.ofNullable(processInstanceKey);
    }

    public Optional<Instant> getStartPublishedAt() {
        return Optional.ofNullable(startPublishedAt);
    }

    public int getStartAttempts() {
        return startAttempts;
    }

    public Optional<String> getLastStartError() {
        return Optional.ofNullable(lastStartError);
    }

    public Optional<String> getResultDecision() {
        return Optional.ofNullable(resultDecision);
    }

    public Optional<String> getResultSummary() {
        return Optional.ofNullable(resultSummary);
    }

    public Optional<String> getResultSpecification() {
        return Optional.ofNullable(resultSpecification);
    }

    public Optional<String> getResultValidation() {
        return Optional.ofNullable(resultValidation);
    }

    public Optional<String> getFailureReason() {
        return Optional.ofNullable(failureReason);
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }

    public Optional<Instant> getCompletedAt() {
        return Optional.ofNullable(completedAt);
    }

    @Override
    public boolean equals(Object o) {
        return this == o || (o instanceof WorkItem other && Objects.equals(id, other.id));
    }

    @Override
    public int hashCode() {
        return Objects.hashCode(id);
    }

    @Override
    public String toString() {
        return "WorkItem{id=%s, status=%s}".formatted(id, status);
    }
}
