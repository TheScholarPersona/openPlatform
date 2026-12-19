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
package org.openplatform.factory.requirements;

import java.util.List;

/**
 * A specification derived from a development order.
 *
 * @param reference Reference to the origin
 * @param title Title
 * @param summary Short summary
 * @param requirements Functional requirements
 * @param acceptanceTests Acceptance tests, each verifies one or more requirements
 * @param openQuestions Open questions to clarify with the requester
 * @param generator Name of the generator that created this specification
 * @param generatorVersion Version of the generator
 */
public record Specification(String reference, String title, String summary, List<Requirement> requirements,
                            List<AcceptanceTest> acceptanceTests, List<String> openQuestions, String generator,
                            String generatorVersion) {

    public Specification {
        requirements = requirements == null ? List.of() : List.copyOf(requirements);
        acceptanceTests = acceptanceTests == null ? List.of() : List.copyOf(acceptanceTests);
        openQuestions = openQuestions == null ? List.of() : List.copyOf(openQuestions);
    }

    /**
     * A functional requirement.
     *
     * @param id Identifier, e.g. {@code REQ-1}
     * @param text Requirement text
     * @param source Origin of the requirement: {@code DESCRIPTION} or {@code ACCEPTANCE_CRITERION}
     */
    public record Requirement(String id, String text, String source) {
    }

    /**
     * An acceptance test derived from an acceptance criterion.
     *
     * @param id Identifier, e.g. {@code AT-1}
     * @param criterion The acceptance criterion
     * @param verifies Ids of the verified requirements
     */
    public record AcceptanceTest(String id, String criterion, List<String> verifies) {

        public AcceptanceTest {
            verifies = verifies == null ? List.of() : List.copyOf(verifies);
        }
    }
}
