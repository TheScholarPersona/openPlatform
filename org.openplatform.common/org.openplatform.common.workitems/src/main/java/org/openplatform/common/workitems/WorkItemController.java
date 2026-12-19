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

import jakarta.validation.Valid;
import jakarta.validation.constraints.Size;
import org.openplatform.common.workitems.api.CreateWorkItemVO;
import org.openplatform.common.workitems.api.ProcessReferenceVO;
import org.openplatform.common.workitems.api.WorkItemResultVO;
import org.openplatform.common.workitems.api.WorkItemVO;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.support.ServletUriComponentsBuilder;

import java.util.UUID;

/**
 * REST API of the work item module.
 *
 * <ul>
 *     <li>{@code POST /api/v1/work-items} - create a WorkItem, optionally idempotent with header {@code Idempotency-Key}</li>
 *     <li>{@code GET /api/v1/work-items/{id}} - read a WorkItem</li>
 * </ul>
 */
@Validated
@RestController
@RequestMapping(WorkItemController.BASE_PATH)
public class WorkItemController {

    /** Base path of the resource. */
    public static final String BASE_PATH = "/api/v1/work-items";
    /** Request header for idempotent creation. */
    public static final String IDEMPOTENCY_KEY = "Idempotency-Key";
    /** Response header that marks an idempotent replay. */
    public static final String IDEMPOTENT_REPLAYED = "Idempotent-Replayed";
    private final WorkItemService service;

    public WorkItemController(WorkItemService service) {
        this.service = service;
    }

    /**
     * Create a WorkItem.
     *
     * @param idempotencyKey Optional idempotency key
     * @param body The request
     * @return 201 with the new WorkItem, or 200 with the existing WorkItem on an idempotent replay
     */
    @PostMapping
    public ResponseEntity<WorkItemVO> create(
            @RequestHeader(name = IDEMPOTENCY_KEY, required = false) @Size(max = 100) String idempotencyKey,
            @Valid @RequestBody CreateWorkItemVO body) {
        var result = service.create(new NewWorkItem(body.title(), body.description(), body.acceptanceCriteria()),
                idempotencyKey);
        var vo = toVO(result.workItem());
        if (!result.created()) {
            return ResponseEntity.ok().header(IDEMPOTENT_REPLAYED, "true").body(vo);
        }
        var location = ServletUriComponentsBuilder.fromCurrentRequest().path("/{id}").buildAndExpand(vo.id()).toUri();
        return ResponseEntity.created(location).body(vo);
    }

    /**
     * Read a WorkItem.
     *
     * @param id The identifier
     * @return The WorkItem
     */
    @GetMapping("/{id}")
    public WorkItemVO findById(@PathVariable UUID id) {
        return toVO(service.findById(id));
    }

    static WorkItemVO toVO(WorkItem w) {
        var process = new ProcessReferenceVO(
                w.getProcessDefinitionId().orElse(null),
                w.getProcessInstanceKey().map(String::valueOf).orElse(null),
                w.getStartPublishedAt().orElse(null),
                w.getStartAttempts(),
                w.getLastStartError().orElse(null));
        WorkItemResultVO result = w.getResultDecision().isPresent() || w.getResultSummary().isPresent()
                ? new WorkItemResultVO(w.getResultDecision().orElse(null), w.getResultSummary().orElse(null),
                w.getResultSpecification().orElse(null), w.getResultValidation().orElse(null))
                : null;
        return new WorkItemVO(w.getId(), w.getTitle(), w.getDescription(), w.getAcceptanceCriteria(),
                w.getStatus().name(), w.getCreatedAt(), w.getUpdatedAt(), w.getCompletedAt().orElse(null), process,
                result, w.getFailureReason().orElse(null));
    }
}
