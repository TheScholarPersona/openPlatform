/*
 * Copyright 2005-2025 the original author or authors.
 * Modifications Copyright 2026 the OpenPlatform authors.
 *
 * Derived from org.openwms.core.test.arch (https://github.com/openwms/org.openwms.core.test.arch).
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

import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.junit.CacheMode;
import com.tngtech.archunit.lang.ArchCondition;
import com.tngtech.archunit.lang.ArchRule;
import com.tngtech.archunit.lang.ConditionEvents;
import com.tngtech.archunit.lang.SimpleConditionEvent;
import org.slf4j.Logger;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.fields;
import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;

/**
 * GlobalRules apply to all OpenPlatform modules. They are executed in every module by the surefire
 * {@code dependenciesToScan} configuration of the parent POM.
 */
@AnalyzeClasses(packages = ArchConstants.ROOT_PACKAGE, cacheMode = CacheMode.PER_CLASS, importOptions = {
        ImportOption.DoNotIncludeTests.class,
        ImportOption.DoNotIncludeJars.class
})
public final class GlobalRules {

    private GlobalRules() {
    }

    /**
     * Modules (second package level below {@code org.openplatform}, e.g. {@code common.workitems}) must be free of cycles.
     */
    @ArchTest
    public static final ArchRule modulesFreeOfCycles = slices()
            .matching("org.openplatform.(*).(*)..")
            .should().beFreeOfCycles()
            .allowEmptyShould(true);

    /**
     * The API package is exposed to clients and must never expose internals.
     */
    @ArchTest
    public static final ArchRule apiMustNotDependOnImpl = noClasses()
            .that().resideInAPackage("..api..")
            .should().dependOnClassesThat().resideInAPackage("..impl..")
            .because("the API package is exposed to the client and should never expose internals")
            .allowEmptyShould(true);

    /**
     * The SPI package defines extension points and must not depend on a concrete implementation.
     */
    @ArchTest
    public static final ArchRule spiMustNotDependOnImpl = noClasses()
            .that().resideInAPackage("..spi..")
            .should().dependOnClassesThat().resideInAPackage("..impl..")
            .because("extension points must not be bound to one implementation")
            .allowEmptyShould(true);

    @ArchTest
    public static final ArchRule loggerDefinition = fields()
            .that().haveRawType(Logger.class)
            .should().bePrivate()
            .andShould().beStatic()
            .andShould().beFinal()
            .because("loggers are defined uniformly")
            .allowEmptyShould(true);

    @ArchTest
    public static final ArchRule typeNamesWithoutNumbers = classes()
            .should(new ArchCondition<>("have a name without numeric values") {
                @Override
                public void check(JavaClass item, ConditionEvents events) {
                    var name = item.getSimpleName();
                    if (!name.isBlank() && !name.matches("(package-info|[A-Z][_$a-zA-Z]+)")) {
                        events.add(SimpleConditionEvent.violated(item, "Class %s contains numeric values".formatted(name)));
                    }
                }
            })
            .allowEmptyShould(true);

    @ArchTest
    public static final ArchRule noIPrefixOnInterfaces = classes()
            .that().areInterfaces()
            .should(new ArchCondition<>("have a name not prefixed with an I") {
                @Override
                public void check(JavaClass item, ConditionEvents events) {
                    if (item.getSimpleName().matches("(I[A-Z][a-z$_]).*")) {
                        events.add(SimpleConditionEvent.violated(item, "Interface %s must not be prefixed with I".formatted(item.getSimpleName())));
                    }
                }
            })
            .because("prefixing interfaces with an I is not a Java convention")
            .allowEmptyShould(true);
}
