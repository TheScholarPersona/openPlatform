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
 * Result of the independent validation of a {@link Specification}.
 *
 * @param valid {@literal true} if there is no error
 * @param errorCount Number of findings with severity ERROR
 * @param warningCount Number of findings with severity WARNING
 * @param criteriaCoverage Share of the acceptance criteria of the request that are covered by acceptance tests (0..1)
 * @param findings All findings
 * @param validator Name of the validator
 */
public record ValidationReport(boolean valid, int errorCount, int warningCount, double criteriaCoverage,
                               List<Finding> findings, String validator) {

    public ValidationReport {
        findings = findings == null ? List.of() : List.copyOf(findings);
    }

    /**
     * Create a report from findings.
     *
     * @param findings The findings
     * @param coverage The criteria coverage
     * @param validator The validator name
     * @return The report
     */
    public static ValidationReport of(List<Finding> findings, double coverage, String validator) {
        var errors = (int) findings.stream().filter(f -> f.severity() == Severity.ERROR).count();
        var warnings = (int) findings.stream().filter(f -> f.severity() == Severity.WARNING).count();
        return new ValidationReport(errors == 0, errors, warnings, coverage, findings, validator);
    }

    /** Severity of a finding. */
    public enum Severity {
        ERROR, WARNING
    }

    /**
     * A single finding.
     *
     * @param severity Severity
     * @param code Stable code, e.g. {@code SPEC_CRITERION_NOT_COVERED}
     * @param message Explanation
     */
    public record Finding(Severity severity, String code, String message) {
    }
}
