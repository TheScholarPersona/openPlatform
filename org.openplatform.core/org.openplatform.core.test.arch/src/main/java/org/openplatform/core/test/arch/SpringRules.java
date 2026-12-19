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

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.junit.CacheMode;
import com.tngtech.archunit.lang.ArchRule;
import org.springframework.context.annotation.Configuration;
import org.springframework.stereotype.Component;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.library.GeneralCodingRules.NO_CLASSES_SHOULD_USE_FIELD_INJECTION;

/**
 * SpringRules define rules for Spring managed components.
 * <p>
 * Changed compared to OpenWMS: no dependency to {@code org.ameba}; restricted visibility is enforced for beans in
 * {@code ..impl..} packages instead of using a {@code @Public} marker annotation.
 */
@AnalyzeClasses(packages = ArchConstants.ROOT_PACKAGE, cacheMode = CacheMode.PER_CLASS, importOptions = {
        ImportOption.DoNotIncludeTests.class,
        ImportOption.DoNotIncludeJars.class
})
public final class SpringRules {

    private SpringRules() {
    }

    /**
     * Implementation beans must not be visible outside their package; they are accessed through their interfaces.
     */
    @ArchTest
    public static final ArchRule implementationBeansMustNotBePublic = classes()
            .that().resideInAPackage("..impl..")
            .and().areMetaAnnotatedWith(Component.class)
            .should().notBePublic()
            .allowEmptyShould(true);

    @ArchTest
    public static final ArchRule noFieldInjection = NO_CLASSES_SHOULD_USE_FIELD_INJECTION;

    @ArchTest
    public static final ArchRule configurationsNamedConfiguration = classes()
            .that().areAnnotatedWith(Configuration.class)
            .should().haveNameMatching(".*Configuration")
            .allowEmptyShould(true);
}
