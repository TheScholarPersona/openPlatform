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
package org.openplatform.core.test.arch;

import com.tngtech.archunit.core.domain.Dependency;
import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.junit.CacheMode;
import com.tngtech.archunit.lang.ArchCondition;
import com.tngtech.archunit.lang.ArchRule;
import com.tngtech.archunit.lang.ConditionEvents;
import com.tngtech.archunit.lang.SimpleConditionEvent;

import java.util.Optional;
import java.util.regex.Pattern;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

/**
 * OpenPlatform specific module rules. They protect the module boundaries and the principle of
 * <em>controlled automation</em>: AI related code (factory) can neither change the workflow state nor bypass the
 * independent quality checks.
 * <p>
 * Within a single module only the classes of that module are analysed. The application module runs the same rules
 * against all modules (see {@code ApplicationArchitectureTest}).
 */
@AnalyzeClasses(packages = ArchConstants.ROOT_PACKAGE, cacheMode = CacheMode.PER_CLASS, importOptions = {
        ImportOption.DoNotIncludeTests.class,
        ImportOption.DoNotIncludeJars.class
})
public final class ModuleRules {

    private static final Pattern MODULE = Pattern.compile("^org\\.openplatform\\.([a-z]+\\.[a-z]+)(\\..*)?$");

    private ModuleRules() {
    }

    /**
     * Camunda is an integration technology. Only the camunda modules may use the Camunda API, business logic stays
     * independent of the process engine.
     */
    @ArchTest
    public static final ArchRule onlyCamundaModuleUsesCamunda = noClasses()
            .that().resideInAPackage("org.openplatform..")
            .and().resideOutsideOfPackages("org.openplatform.camunda..", "org.openplatform.app..")
            .should().dependOnClassesThat().resideInAnyPackage("io.camunda..")
            .because("business logic must be separated from the process engine (ADR-0005)")
            .allowEmptyShould(true);

    /**
     * Business modules must not know the orchestration layer.
     */
    @ArchTest
    public static final ArchRule businessModulesDoNotDependOnOrchestration = noClasses()
            .that().resideInAnyPackage("org.openplatform.common..", "org.openplatform.factory..", "org.openplatform.core..")
            .should().dependOnClassesThat().resideInAnyPackage("org.openplatform.camunda..", "org.openplatform.app..")
            .allowEmptyShould(true);

    /**
     * Factory components (specification generators, later AI agents) must not depend on the work item module. They
     * receive input and return output; persisting results and changing states is done by the orchestration only.
     */
    @ArchTest
    public static final ArchRule factoryCannotChangeWorkItemState = noClasses()
            .that().resideInAPackage("org.openplatform.factory..")
            .should().dependOnClassesThat().resideInAnyPackage("org.openplatform.common..")
            .because("AI agents must not change states or bypass quality controls on their own (ADR-0006)")
            .allowEmptyShould(true);

    /**
     * Model provider SDKs are an integration technology like Camunda. Only the model abstraction module may use them,
     * so that providers stay exchangeable (ADR-0012).
     */
    @ArchTest
    public static final ArchRule onlyModelModuleUsesProviderSdks = noClasses()
            .that().resideInAPackage("org.openplatform..")
            .and().resideOutsideOfPackages("org.openplatform.ai.models..")
            .should().dependOnClassesThat().resideInAnyPackage("org.springframework.ai..", "com.openai..", "com.anthropic..")
            .because("AI providers must be exchangeable without changes outside the model module (ADR-0012)")
            .allowEmptyShould(true);

    /**
     * The AI modules provide generic agent capabilities. They know neither business objects nor the orchestration,
     * therefore an agent cannot change states, store results or influence the workflow (ADR-0006, ADR-0013).
     */
    @ArchTest
    public static final ArchRule aiModulesAreIndependentOfBusinessAndOrchestration = noClasses()
            .that().resideInAPackage("org.openplatform.ai..")
            .should().dependOnClassesThat().resideInAnyPackage("org.openplatform.common..", "org.openplatform.factory..",
                    "org.openplatform.camunda..", "org.openplatform.app..")
            .because("AI agents must not change states or bypass quality controls on their own (ADR-0006)")
            .allowEmptyShould(true);

    /**
     * Implementation packages are internal to their module.
     */
    @ArchTest
    public static final ArchRule implPackagesAreModuleInternal = classes()
            .that().resideInAPackage("org.openplatform..")
            .should(notDependOnImplOfOtherModules())
            .allowEmptyShould(true);

    private static ArchCondition<JavaClass> notDependOnImplOfOtherModules() {
        return new ArchCondition<>("not depend on impl packages of other modules") {
            @Override
            public void check(JavaClass origin, ConditionEvents events) {
                var originModule = moduleOf(origin.getPackageName());
                for (Dependency dependency : origin.getDirectDependenciesFromSelf()) {
                    var target = dependency.getTargetClass();
                    var targetPackage = target.getPackageName();
                    if (!targetPackage.contains(".impl")) {
                        continue;
                    }
                    var targetModule = moduleOf(targetPackage);
                    if (targetModule.isPresent() && !targetModule.equals(originModule)) {
                        events.add(SimpleConditionEvent.violated(dependency, dependency.getDescription()));
                    }
                }
            }
        };
    }

    static Optional<String> moduleOf(String packageName) {
        var matcher = MODULE.matcher(packageName);
        return matcher.matches() ? Optional.of(matcher.group(1)) : Optional.empty();
    }
}
