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

/**
 * Determines the final {@link WorkItemStatus} from the evaluation decision and an optional manual review.
 * <p>
 * This is business logic and therefore intentionally not part of the BPMN model or a job worker.
 */
public final class WorkItemOutcomePolicy {

    /** Decision value: result accepted. */
    public static final String APPROVED = "APPROVED";
    /** Decision value: result rejected. */
    public static final String REJECTED = "REJECTED";
    /** Decision value: a human has to review the result. */
    public static final String REVIEW = "REVIEW";

    private WorkItemOutcomePolicy() {
    }

    /**
     * Resolve the final outcome.
     *
     * @param decision The evaluation decision ({@code APPROVED}, {@code REJECTED}, {@code REVIEW})
     * @param reviewApproved Result of the manual review, {@literal null} if no review took place or it timed out
     * @return The resolved outcome
     */
    public static Outcome resolve(String decision, Boolean reviewApproved) {
        if (decision == null) {
            return new Outcome(WorkItemStatus.FAILED, "No evaluation decision available");
        }
        return switch (decision) {
            case APPROVED -> new Outcome(WorkItemStatus.COMPLETED, "Specification approved automatically");
            case REJECTED -> new Outcome(WorkItemStatus.REJECTED, "Specification rejected by the evaluation");
            case REVIEW -> {
                if (reviewApproved == null) {
                    yield new Outcome(WorkItemStatus.REJECTED, "Manual review was not completed in time");
                }
                yield reviewApproved
                        ? new Outcome(WorkItemStatus.COMPLETED, "Specification approved by manual review")
                        : new Outcome(WorkItemStatus.REJECTED, "Specification rejected by manual review");
            }
            default -> new Outcome(WorkItemStatus.FAILED, "Unknown evaluation decision: " + decision);
        };
    }

    /**
     * @param status The final status
     * @param summary A human readable explanation
     */
    public record Outcome(WorkItemStatus status, String summary) {
    }
}
