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
package org.openplatform.camunda.integration;

import io.camunda.zeebe.model.bpmn.Bpmn;
import io.camunda.zeebe.model.bpmn.instance.BoundaryEvent;
import io.camunda.zeebe.model.bpmn.instance.ServiceTask;
import io.camunda.zeebe.model.bpmn.instance.zeebe.ZeebeIoMapping;
import io.camunda.zeebe.model.bpmn.instance.zeebe.ZeebeOutput;
import io.camunda.zeebe.model.bpmn.instance.zeebe.ZeebeTaskDefinition;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Modifier;
import java.util.Arrays;
import java.util.Set;
import java.util.stream.Collectors;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Validates the BPMN model against the BPMN schema and checks that it matches the constants used by the workers. The
 * full semantic validation by the engine happens in the integration tests.
 */
class ProcessModelTest {

    private static final String MODEL = "/processes/work-item-processing.bpmn";

    @Test
    void modelShouldBeValidAndMatchTheConstants() throws Exception {
        try (var in = getClass().getResourceAsStream(MODEL)) {
            var model = Bpmn.readModelFromStream(in);
            Bpmn.validateModel(model);

            assertThat((Object) model.getModelElementById(ProcessConstants.PROCESS_ID)).as("process id").isNotNull();
            var jobTypes = model.getModelElementsByType(ServiceTask.class).stream()
                    .map(t -> t.getSingleExtensionElement(ZeebeTaskDefinition.class).getType())
                    .collect(Collectors.toSet());
            assertThat(jobTypes).containsExactlyInAnyOrderElementsOf(constantsStartingWith("JOB_"));
        }
    }

    @Test
    void generationFailureShouldPropagateReasonToProcess() throws Exception {
        try (var in = getClass().getResourceAsStream(MODEL)) {
            var model = Bpmn.readModelFromStream(in);
            BoundaryEvent boundary = model.getModelElementById("Boundary_GenerationFailed");
            var mapping = boundary.getSingleExtensionElement(ZeebeIoMapping.class);

            assertThat(mapping).as("output mapping of the error boundary event").isNotNull();
            assertThat(mapping.getOutputs()).extracting(ZeebeOutput::getTarget)
                    .contains(ProcessConstants.VAR_FAILURE_REASON);
        }
    }

    @Test
    void decisionAndFormShouldExist() {
        assertThat(getClass().getResource("/decisions/specification-evaluation.dmn")).isNotNull();
        assertThat(getClass().getResource("/forms/specification-review.form")).isNotNull();
    }

    private static Set<String> constantsStartingWith(String prefix) {
        return Arrays.stream(ProcessConstants.class.getFields())
                .filter(f -> Modifier.isStatic(f.getModifiers()) && f.getName().startsWith(prefix))
                .map(f -> {
                    try {
                        return (String) f.get(null);
                    } catch (IllegalAccessException e) {
                        throw new IllegalStateException(e);
                    }
                })
                .collect(Collectors.toSet());
    }
}
