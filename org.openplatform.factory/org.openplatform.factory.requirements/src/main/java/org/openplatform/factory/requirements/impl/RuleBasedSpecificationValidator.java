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
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.ValidationReport;
import org.openplatform.factory.requirements.ValidationReport.Finding;
import org.openplatform.factory.requirements.ValidationReport.Severity;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

/**
 * Rule based validator. It checks a specification against the original request and is deliberately independent of
 * any generator (principle of independent verification, ADR-0006).
 */
class RuleBasedSpecificationValidator {

    static final String NAME = "rule-based-v2";
    /** Terms that make a requirement hard to verify (German and English). */
    static final List<String> VAGUE_TERMS = List.of("schnell", "einfach", "benutzerfreundlich", "intuitiv", "modern",
            "schön", "flexibel", "usw", "fast", "easy", "user-friendly", "intuitive", "nice", "flexible", "etc");
    private static final Pattern WORD = Pattern.compile("[\\p{L}-]+");

    ValidationReport validate(SpecificationRequest request, Specification spec) {
        var findings = new ArrayList<Finding>();
        if (spec.title() == null || spec.title().isBlank()) {
            findings.add(new Finding(Severity.ERROR, "SPEC_TITLE_MISSING", "The specification has no title"));
        }
        if (spec.requirements().isEmpty()) {
            findings.add(new Finding(Severity.ERROR, "SPEC_NO_REQUIREMENTS", "The specification has no requirements"));
        }
        if (request.acceptanceCriteria().isEmpty()) {
            findings.add(new Finding(Severity.ERROR, "SPEC_NO_ACCEPTANCE_CRITERIA",
                    "The order has no acceptance criteria, the result cannot be verified"));
        }
        structure(spec, findings);
        var requirementIds = spec.requirements().stream().map(Specification.Requirement::id).collect(Collectors.toSet());
        spec.acceptanceTests().forEach(test -> test.verifies().stream()
                .filter(id -> !requirementIds.contains(id))
                .forEach(id -> findings.add(new Finding(Severity.ERROR, "SPEC_UNKNOWN_REQUIREMENT_REFERENCE",
                        "Acceptance test %s references the unknown requirement %s".formatted(test.id(), id)))));
        var coverage = coverage(request, spec, findings);
        vagueTerms(request).forEach(term -> findings.add(new Finding(Severity.WARNING, "SPEC_VAGUE_TERM",
                "The term '%s' is not verifiable, please quantify it".formatted(term))));
        if (!spec.openQuestions().isEmpty()) {
            findings.add(new Finding(Severity.WARNING, "SPEC_OPEN_QUESTIONS",
                    "The specification contains %d open question(s)".formatted(spec.openQuestions().size())));
        }
        return ValidationReport.of(findings, coverage, NAME);
    }

    /**
     * Structural checks that matter for generators that are not deterministic (AI agents): unique ids, no empty
     * requirements, every acceptance test verifies something.
     */
    private static void structure(Specification spec, List<Finding> findings) {
        var ids = new HashSet<String>();
        for (var requirement : spec.requirements()) {
            if (requirement.id() == null || requirement.id().isBlank() || !ids.add(requirement.id())) {
                findings.add(new Finding(Severity.ERROR, "SPEC_INVALID_REQUIREMENT_ID",
                        "Requirement id '%s' is missing or not unique".formatted(requirement.id())));
            }
            if (requirement.text() == null || requirement.text().isBlank()) {
                findings.add(new Finding(Severity.ERROR, "SPEC_EMPTY_REQUIREMENT",
                        "Requirement %s has no text".formatted(requirement.id())));
            }
        }
        var testIds = new HashSet<String>();
        for (var test : spec.acceptanceTests()) {
            if (test.id() == null || test.id().isBlank() || !testIds.add(test.id())) {
                findings.add(new Finding(Severity.ERROR, "SPEC_INVALID_TEST_ID",
                        "Acceptance test id '%s' is missing or not unique".formatted(test.id())));
            }
            if (test.verifies().isEmpty()) {
                findings.add(new Finding(Severity.ERROR, "SPEC_TEST_WITHOUT_REQUIREMENT",
                        "Acceptance test %s verifies no requirement".formatted(test.id())));
            }
        }
    }

    private static double coverage(SpecificationRequest request, Specification spec, List<Finding> findings) {
        if (request.acceptanceCriteria().isEmpty()) {
            return 0.0;
        }
        var tested = spec.acceptanceTests().stream()
                .map(t -> normalize(t.criterion()))
                .collect(Collectors.toSet());
        var covered = 0;
        for (var criterion : request.acceptanceCriteria()) {
            if (tested.contains(normalize(criterion))) {
                covered++;
            } else {
                findings.add(new Finding(Severity.ERROR, "SPEC_CRITERION_NOT_COVERED",
                        "The acceptance criterion '%s' is not covered by an acceptance test".formatted(criterion)));
            }
        }
        return (double) covered / request.acceptanceCriteria().size();
    }

    private static List<String> vagueTerms(SpecificationRequest request) {
        var words = new HashSet<String>();
        var texts = new ArrayList<String>(request.acceptanceCriteria());
        texts.add(request.description());
        texts.forEach(text -> WORD.matcher(text.toLowerCase(Locale.ROOT)).results().forEach(m -> words.add(m.group())));
        return VAGUE_TERMS.stream().filter(words::contains).toList();
    }

    private static String normalize(String text) {
        return text == null ? "" : text.strip().toLowerCase(Locale.ROOT);
    }
}
