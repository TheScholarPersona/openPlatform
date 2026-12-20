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

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class DeterministicSpecificationGeneratorTest {

    private final DeterministicSpecificationGenerator testee = new DeterministicSpecificationGenerator();

    @Test
    void shouldDeriveRequirementsAndAcceptanceTests() {
        var request = new SpecificationRequest("ref-1", "Projektwebsite erstellen",
                "Erstelle eine Website mit Kontaktformular.",
                List.of("Die Startseite ist erreichbar.", "Das Kontaktformular prüft Pflichtfelder."));

        var spec = testee.generate(request);

        assertThat(spec.reference()).isEqualTo("ref-1");
        assertThat(spec.provenance().kind()).isEqualTo(Specification.GenerationKind.DETERMINISTIC);
        assertThat(spec.summary()).isEqualTo("Projektwebsite erstellen: Erstelle eine Website mit Kontaktformular.");
        assertThat(spec.requirements()).hasSize(3);
        assertThat(spec.requirements().getFirst().source()).isEqualTo("DESCRIPTION");
        assertThat(spec.acceptanceTests()).hasSize(2);
        assertThat(spec.acceptanceTests().get(1).verifies()).containsExactly("REQ-3");
        assertThat(spec.openQuestions()).isEmpty();
        assertThat(spec.generator()).isEqualTo("deterministic");
    }

    @Test
    void shouldBeDeterministic() {
        var request = new SpecificationRequest("r", "T", "Satz eins. Satz zwei! Satz drei?", List.of("A"));
        assertThat(testee.generate(request)).isEqualTo(testee.generate(request));
    }

    @Test
    void shouldRaiseOpenQuestionsForIncompleteRequests() {
        var spec = testee.generate(new SpecificationRequest("r", "T", "Kurz.", List.of()));
        assertThat(spec.openQuestions()).hasSize(2);
        assertThat(spec.acceptanceTests()).isEmpty();
    }

    @Test
    void shouldSplitSentences() {
        assertThat(DeterministicSpecificationGenerator.sentences(" Eins. Zwei!  Drei? "))
                .containsExactly("Eins.", "Zwei!", "Drei?");
    }
}
