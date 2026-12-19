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

import java.util.EnumSet;
import java.util.Set;

/**
 * Lifecycle states of a {@link WorkItem}.
 *
 * <pre>
 * ACCEPTED --&gt; PROCESSING --&gt; COMPLETED | REJECTED | FAILED
 * ACCEPTED --&gt; FAILED (process could not be started)
 * </pre>
 */
public enum WorkItemStatus {

    /** The order was accepted and stored, the process is (about to be) started. */
    ACCEPTED,
    /** The process works on the order. */
    PROCESSING,
    /** The result was approved and stored. */
    COMPLETED,
    /** The result was rejected by the evaluation or the reviewer. */
    REJECTED,
    /** Processing failed due to an error. */
    FAILED;

    private static final Set<WorkItemStatus> TERMINAL = EnumSet.of(COMPLETED, REJECTED, FAILED);

    /**
     * @return {@literal true} if no further state change is possible
     */
    public boolean isTerminal() {
        return TERMINAL.contains(this);
    }

    /**
     * @param target The requested next state
     * @return {@literal true} if the transition from this state to {@code target} is allowed
     */
    public boolean canTransitionTo(WorkItemStatus target) {
        return switch (this) {
            case ACCEPTED -> target == PROCESSING || target == FAILED;
            case PROCESSING -> target.isTerminal();
            case COMPLETED, REJECTED, FAILED -> false;
        };
    }
}
