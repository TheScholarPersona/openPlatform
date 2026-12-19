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

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class WorkItemTest {

    private static final Instant NOW = Instant.parse("2026-12-19T10:00:00Z");
    private static final NewWorkItem INPUT = new NewWorkItem(" Titel ", "Beschreibung.", List.of(" A ", "B"));

    @Test
    void shouldBeAcceptedWhenCreated() {
        var workItem = new WorkItem(UUID.randomUUID(), INPUT, "key-1", NOW);

        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.ACCEPTED);
        assertThat(workItem.getTitle()).isEqualTo("Titel");
        assertThat(workItem.getAcceptanceCriteria()).containsExactly("A", "B");
        assertThat(workItem.getIdempotencyKey()).contains("key-1");
        assertThat(workItem.getRequestHash()).hasSize(64);
        assertThat(workItem.getProcessInstanceKey()).isEmpty();
    }

    @Test
    void shouldGoThroughTheHappyPath() {
        var workItem = new WorkItem(UUID.randomUUID(), INPUT, null, NOW);
        workItem.markStartPublished("process", NOW);
        workItem.startProcessing(42L, NOW.plusSeconds(1));

        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.PROCESSING);
        assertThat(workItem.isBoundTo(42L)).isTrue();
        assertThat(workItem.isBoundTo(43L)).isFalse();

        workItem.finish(new WorkItemResult(WorkItemStatus.COMPLETED, "APPROVED", "ok", "{}", "{}"), NOW.plusSeconds(2));

        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.COMPLETED);
        assertThat(workItem.getCompletedAt()).contains(NOW.plusSeconds(2));
        assertThat(workItem.getResultDecision()).contains("APPROVED");
    }

    @Test
    void shouldNotAllowIllegalTransitions() {
        var workItem = new WorkItem(UUID.randomUUID(), INPUT, null, NOW);
        var result = new WorkItemResult(WorkItemStatus.COMPLETED, "APPROVED", "ok", null, null);

        assertThatThrownBy(() -> workItem.finish(result, NOW))
                .isInstanceOf(WorkItemNotProcessableException.class)
                .hasMessageContaining("ACCEPTED to COMPLETED");
    }

    @Test
    void shouldRecordStartFailures() {
        var workItem = new WorkItem(UUID.randomUUID(), INPUT, null, NOW);
        workItem.recordStartFailure("down", NOW.plusSeconds(10), NOW);

        assertThat(workItem.getStartAttempts()).isEqualTo(1);
        assertThat(workItem.getLastStartError()).contains("down");

        workItem.fail("gave up", NOW);
        assertThat(workItem.getStatus()).isEqualTo(WorkItemStatus.FAILED);
        assertThat(workItem.getFailureReason()).contains("gave up");
    }

    @ParameterizedTest
    @CsvSource({
            "ACCEPTED,PROCESSING,true", "ACCEPTED,FAILED,true", "ACCEPTED,COMPLETED,false",
            "PROCESSING,COMPLETED,true", "PROCESSING,REJECTED,true", "PROCESSING,FAILED,true", "PROCESSING,ACCEPTED,false",
            "COMPLETED,FAILED,false", "REJECTED,COMPLETED,false", "FAILED,PROCESSING,false"
    })
    void shouldDefineAllowedTransitions(WorkItemStatus from, WorkItemStatus to, boolean allowed) {
        assertThat(from.canTransitionTo(to)).isEqualTo(allowed);
    }

    @Test
    void shouldRequireTerminalStatusForResults() {
        assertThatThrownBy(() -> new WorkItemResult(WorkItemStatus.PROCESSING, null, null, null, null))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void fingerprintShouldIgnoreSurroundingWhitespaceButNotContent() {
        var a = new NewWorkItem("T", "D", List.of("X"));
        var b = new NewWorkItem(" T ", "D ", List.of(" X"));
        var c = new NewWorkItem("T", "D", List.of("Y"));

        assertThat(a.fingerprint()).isEqualTo(b.fingerprint()).isNotEqualTo(c.fingerprint());
    }
}
