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
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

interface WorkItemRepository extends JpaRepository<WorkItem, UUID> {

    Optional<WorkItem> findByIdempotencyKey(String idempotencyKey);

    /**
     * Find the ids of accepted WorkItems whose process start is due. Rows are locked with {@code SKIP LOCKED} so that
     * several application instances can dispatch concurrently without blocking each other.
     */
    @Query(value = """
            SELECT id FROM work_item
             WHERE status = 'ACCEPTED' AND start_published_at IS NULL AND next_start_attempt_at <= :now
             ORDER BY next_start_attempt_at
             LIMIT :limit
             FOR UPDATE SKIP LOCKED
            """, nativeQuery = true)
    List<UUID> lockDueForStart(@Param("now") Instant now, @Param("limit") int limit);

    /**
     * Lock a single WorkItem if its process start is still pending.
     */
    @Query(value = """
            SELECT id FROM work_item
             WHERE id = :id AND status = 'ACCEPTED' AND start_published_at IS NULL
             FOR UPDATE SKIP LOCKED
            """, nativeQuery = true)
    Optional<UUID> lockPendingStart(@Param("id") UUID id);
}
