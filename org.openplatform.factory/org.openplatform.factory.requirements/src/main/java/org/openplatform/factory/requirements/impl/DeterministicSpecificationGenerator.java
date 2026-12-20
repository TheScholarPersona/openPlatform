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
package org.openplatform.factory.requirements.impl;

import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.Specification.AcceptanceTest;
import org.openplatform.factory.requirements.Specification.Requirement;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.spi.SpecificationGenerator;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Deterministic, template based generator: the same input always leads to the same specification. Serves as reference
 * implementation of the {@link SpecificationGenerator} SPI and as fallback without an AI provider.
 * <p>
 * Rules:
 * <ul>
 *     <li>every sentence of the description becomes a requirement (source {@code DESCRIPTION})</li>
 *     <li>every acceptance criterion becomes a requirement (source {@code ACCEPTANCE_CRITERION}) and an acceptance
 *     test that verifies it</li>
 *     <li>open questions are raised for missing acceptance criteria or a very short description</li>
 * </ul>
 */
class DeterministicSpecificationGenerator implements SpecificationGenerator {

    static final String NAME = "deterministic";
    static final String VERSION = "1";
    static final int MIN_DESCRIPTION_LENGTH = 20;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public String version() {
        return VERSION;
    }

    @Override
    public Specification generate(SpecificationRequest request) {
        var requirements = new ArrayList<Requirement>();
        var sentences = sentences(request.description());
        for (var sentence : sentences) {
            requirements.add(new Requirement("REQ-" + (requirements.size() + 1), sentence, "DESCRIPTION"));
        }
        var tests = new ArrayList<AcceptanceTest>();
        for (var criterion : request.acceptanceCriteria()) {
            var text = criterion.strip();
            var requirementId = "REQ-" + (requirements.size() + 1);
            requirements.add(new Requirement(requirementId, text, "ACCEPTANCE_CRITERION"));
            tests.add(new AcceptanceTest("AT-" + (tests.size() + 1), text, List.of(requirementId)));
        }
        var openQuestions = new ArrayList<String>();
        if (request.acceptanceCriteria().isEmpty()) {
            openQuestions.add("Which acceptance criteria define that the order is fulfilled?");
        }
        if (request.description().strip().length() < MIN_DESCRIPTION_LENGTH) {
            openQuestions.add("Please describe the expected result in more detail.");
        }
        var summary = sentences.isEmpty() ? request.title().strip() : request.title().strip() + ": " + sentences.getFirst();
        return new Specification(request.reference(), request.title().strip(), summary, requirements, tests,
                openQuestions, NAME, VERSION, Specification.Provenance.deterministic());
    }

    static List<String> sentences(String text) {
        return Arrays.stream(text.strip().split("(?<=[.!?])\\s+"))
                .map(String::strip)
                .filter(s -> !s.isEmpty())
                .toList();
    }
}
