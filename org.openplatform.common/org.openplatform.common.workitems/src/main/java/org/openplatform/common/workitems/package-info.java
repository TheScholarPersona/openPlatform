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
/**
 * Business object {@code WorkItem}: a development order that is accepted, processed, checked and completed.
 * <p>
 * Package layout (OpenWMS convention): the root package contains the public module API (service interface,
 * entity, value types, REST controller), {@code api} the client contract (view objects), {@code spi} extension points
 * implemented by other modules, {@code events} published domain events and {@code impl} the internal implementation.
 */
package org.openplatform.common.workitems;
