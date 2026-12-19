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
package org.openplatform.camunda.integration.workers;

import io.camunda.client.exception.BpmnError;
import org.junit.jupiter.api.Test;
import org.openplatform.factory.requirements.SpecificationGenerationException;
import org.openplatform.factory.requirements.SpecificationService;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class SpecificationJobWorkersTest {

    private final SpecificationService service = mock(SpecificationService.class);
    private final SpecificationJobWorkers testee = new SpecificationJobWorkers(service);

    @Test
    void generationFailuresShouldEndWithBpmnErrorAndReason() {
        when(service.generate(any())).thenThrow(new SpecificationGenerationException("model refused"));

        assertThatThrownBy(() -> testee.generate("id", "t", "d", List.of()))
                .isInstanceOfSatisfying(BpmnError.class, e -> {
                    assertThat(e.getErrorCode()).isEqualTo("SPECIFICATION_GENERATION_FAILED");
                    assertThat(e.getVariables()).isEqualTo(java.util.Map.of("failureReason", "model refused"));
                });
    }
}
