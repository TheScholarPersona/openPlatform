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
import org.openplatform.factory.requirements.SpecificationGenerationException;
import org.openplatform.factory.requirements.SpecificationRequest;
import org.openplatform.factory.requirements.spi.SpecificationGenerator;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class SpecificationServiceImplTest {

    private static final SpecificationRequest REQUEST = new SpecificationRequest("r", "T", "Beschreibung.", List.of("A"));

    @Test
    void shouldSelectConfiguredGenerator() {
        var testee = new SpecificationServiceImpl(List.of(new DeterministicSpecificationGenerator(), stub("other", null)),
                "deterministic", new RuleBasedSpecificationValidator());
        assertThat(testee.generate(REQUEST).generator()).isEqualTo("deterministic");
    }

    @Test
    void shouldFailOnUnknownGenerator() {
        assertThatThrownBy(() -> new SpecificationServiceImpl(List.of(new DeterministicSpecificationGenerator()),
                "gpt", new RuleBasedSpecificationValidator()))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("gpt");
    }

    @Test
    void shouldTranslateMissingResultIntoBusinessError() {
        var testee = new SpecificationServiceImpl(List.of(stub("null", null)), "null", new RuleBasedSpecificationValidator());
        assertThatThrownBy(() -> testee.generate(REQUEST))
                .isInstanceOf(SpecificationGenerationException.class)
                .extracting("errorCode").isEqualTo("SPECIFICATION_GENERATION_FAILED");
    }

    private static SpecificationGenerator stub(String name, Specification result) {
        return new SpecificationGenerator() {
            @Override
            public String name() {
                return name;
            }

            @Override
            public String version() {
                return "0";
            }

            @Override
            public Specification generate(SpecificationRequest request) {
                return result;
            }
        };
    }
}
