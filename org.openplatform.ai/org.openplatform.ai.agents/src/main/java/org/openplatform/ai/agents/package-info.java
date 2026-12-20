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
 * AI agents (public API of the module): versioned agent profiles and a controlled runtime that enforces cost and time
 * limits and parses the output into a typed result. Agents have no tools and no access to OpenPlatform state; their
 * results are always validated independently by the caller (ADR-0006, ADR-0013).
 */
package org.openplatform.ai.agents;
