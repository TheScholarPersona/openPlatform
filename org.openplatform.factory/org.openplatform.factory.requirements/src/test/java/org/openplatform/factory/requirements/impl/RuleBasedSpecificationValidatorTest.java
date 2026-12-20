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

import org.junit.jupiter.api.Test;
import org.openplatform.factory.requirements.Specification;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.ValidationReport.Finding;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class RuleBasedSpecificationValidatorTest {

    private final RuleBasedSpecificationValidator testee = new RuleBasedSpecificationValidator();
    private final DeterministicSpecificationGenerator generator = new DeterministicSpecificationGenerator();

    @Test
    void shouldAcceptCompleteSpecification() {
        var request = new SpecificationRequest("r", "Projektwebsite erstellen", "Erstelle eine Website mit Kontaktformular.",
                List.of("Die Startseite ist erreichbar.", "Das Kontaktformular prüft Pflichtfelder."));

        var report = testee.validate(request, generator.generate(request));

        assertThat(report.valid()).isTrue();
        assertThat(report.errorCount()).isZero();
        assertThat(report.warningCount()).isZero();
        assertThat(report.criteriaCoverage()).isEqualTo(1.0);
    }

    @Test
    void shouldReportMissingAcceptanceCriteriaAsError() {
        var request = new SpecificationRequest("r", "T", "Erstelle eine Website mit Kontaktformular.", List.of());

        var report = testee.validate(request, generator.generate(request));

        assertThat(report.valid()).isFalse();
        assertThat(report.findings()).extracting(Finding::code).contains("SPEC_NO_ACCEPTANCE_CRITERIA");
        assertThat(report.criteriaCoverage()).isZero();
    }

    @Test
    void shouldReportVagueTermsAsWarning() {
        var request = new SpecificationRequest("r", "T", "Erstelle eine moderne Website mit Kontaktformular.",
                List.of("Die Seite lädt schnell."));

        var report = testee.validate(request, generator.generate(request));

        assertThat(report.valid()).isTrue();
        assertThat(report.warningCount()).isEqualTo(1);
        assertThat(report.findings()).extracting(Finding::code).containsExactly("SPEC_VAGUE_TERM");
    }

    @Test
    void shouldDetectUncoveredCriteriaIndependentlyOfTheGenerator() {
        var request = new SpecificationRequest("r", "T", "Erstelle eine Website mit Kontaktformular.",
                List.of("Kriterium A", "Kriterium B"));
        // A faulty generator (e.g. a hallucinating AI agent) that drops one criterion and references an unknown requirement
        var spec = new Specification("r", "T", "s",
                List.of(new Specification.Requirement("REQ-1", "Kriterium A", "ACCEPTANCE_CRITERION")),
                List.of(new Specification.AcceptanceTest("AT-1", "Kriterium A", List.of("REQ-1", "REQ-99"))),
                List.of(), "faulty", "0", null);

        var report = testee.validate(request, spec);

        assertThat(report.valid()).isFalse();
        assertThat(report.criteriaCoverage()).isEqualTo(0.5);
        assertThat(report.findings()).extracting(Finding::code)
                .contains("SPEC_CRITERION_NOT_COVERED", "SPEC_UNKNOWN_REQUIREMENT_REFERENCE");
    }

    @Test
    void shouldDetectStructuralErrors() {
        var request = new SpecificationRequest("r", "T", "Erstelle eine Website mit Kontaktformular.", List.of("Kriterium A"));
        var spec = new Specification("r", "T", "s",
                List.of(new Specification.Requirement("REQ-1", "Kriterium A", "ACCEPTANCE_CRITERION"),
                        new Specification.Requirement("REQ-1", " ", "DESCRIPTION")),
                List.of(new Specification.AcceptanceTest("AT-1", "Kriterium A", List.of("REQ-1")),
                        new Specification.AcceptanceTest("AT-1", null, List.of())),
                List.of(), "faulty", "0", null);

        var report = testee.validate(request, spec);

        assertThat(report.valid()).isFalse();
        assertThat(report.criteriaCoverage()).isEqualTo(1.0);
        assertThat(report.findings()).extracting(Finding::code).contains("SPEC_INVALID_REQUIREMENT_ID",
                "SPEC_EMPTY_REQUIREMENT", "SPEC_INVALID_TEST_ID", "SPEC_TEST_WITHOUT_REQUIREMENT");
    }
}
