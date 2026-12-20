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
package org.openplatform.app;

import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.openplatform.core.test.arch.GlobalRules;
import org.openplatform.core.test.arch.ModuleRules;

import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;

/**
 * Runs the module rules against all OpenPlatform modules together. The module-local rules only see the classes of
 * one module; cross-module violations (cycles, forbidden dependencies) are only visible here.
 */
class ApplicationArchitectureTest {

    private static JavaClasses classes;

    @BeforeAll
    static void importAllModules() {
        classes = new ClassFileImporter()
                .withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS)
                .importPackages("org.openplatform");
    }

    @Test
    void modulesAreFreeOfCycles() {
        slices().matching("org.openplatform.(*).(*)..").should().beFreeOfCycles().check(classes);
    }

    @Test
    void apiAndSpiDoNotDependOnImpl() {
        GlobalRules.apiMustNotDependOnImpl.check(classes);
        GlobalRules.spiMustNotDependOnImpl.check(classes);
    }

    @Test
    void onlyCamundaModuleUsesCamunda() {
        ModuleRules.onlyCamundaModuleUsesCamunda.check(classes);
    }

    @Test
    void businessModulesDoNotDependOnOrchestration() {
        ModuleRules.businessModulesDoNotDependOnOrchestration.check(classes);
    }

    @Test
    void factoryCannotChangeWorkItemState() {
        ModuleRules.factoryCannotChangeWorkItemState.check(classes);
    }

    @Test
    void onlyModelModuleUsesProviderSdks() {
        ModuleRules.onlyModelModuleUsesProviderSdks.check(classes);
    }

    @Test
    void aiModulesAreIndependentOfBusinessAndOrchestration() {
        ModuleRules.aiModulesAreIndependentOfBusinessAndOrchestration.check(classes);
    }

    @Test
    void implPackagesAreModuleInternal() {
        ModuleRules.implPackagesAreModuleInternal.check(classes);
    }
}
