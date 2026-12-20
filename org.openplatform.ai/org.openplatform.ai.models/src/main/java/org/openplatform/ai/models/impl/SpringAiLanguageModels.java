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
package org.openplatform.ai.models.impl;

import org.openplatform.ai.models.LanguageModels;
import org.openplatform.ai.models.ModelPricing;
import org.openplatform.ai.models.ModelProfile;
import org.openplatform.ai.models.ModelRequest;
import org.openplatform.ai.models.ModelResponse;
import org.openplatform.ai.models.ModelUnavailableException;
import org.openplatform.ai.models.TokenUsage;
import org.openplatform.ai.models.UnknownModelProfileException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.ai.chat.messages.SystemMessage;
import org.springframework.ai.chat.messages.UserMessage;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.model.ChatResponse;
import org.springframework.ai.chat.prompt.Prompt;

import java.time.Clock;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BiFunction;

/**
 * {@link LanguageModels} based on Spring AI. Each request runs on a virtual thread and is bounded by the requested
 * timeout (and the profile's request timeout); the provider clients additionally use the profile timeout.
 */
class SpringAiLanguageModels implements LanguageModels, AutoCloseable {

    private static final Logger LOGGER = LoggerFactory.getLogger(SpringAiLanguageModels.class);
    private final Map<String, Entry> entries = new LinkedHashMap<>();
    private final ExecutorService executor = Executors.newVirtualThreadPerTaskExecutor();
    private final Clock clock;

    SpringAiLanguageModels(ModelsProperties properties, BiFunction<String, ModelsProperties.Profile, ChatModel> factory,
                           Clock clock) {
        this.clock = clock;
        properties.profiles().forEach((name, profile) -> {
            var pricing = new ModelPricing(profile.pricing().inputPerMillionTokens(),
                    profile.pricing().outputPerMillionTokens(), profile.pricing().currency());
            var description = new ModelProfile(name, profile.provider().id(), profile.model(), pricing,
                    profile.requestTimeout());
            entries.put(name, new Entry(description, profile, factory.apply(name, profile)));
            if (pricing.isFree()) {
                LOGGER.warn("Model profile [{}] has no pricing configured, cost limits cannot be enforced for it", name);
            }
            LOGGER.info("Model profile [{}] configured: provider [{}], model [{}]", name, description.provider(),
                    description.model());
        });
    }

    @Override
    public Set<String> profileNames() {
        return new TreeSet<>(entries.keySet());
    }

    @Override
    public ModelProfile profile(String name) {
        return entry(name).description();
    }

    @Override
    public ModelResponse call(ModelRequest request) {
        var entry = entry(request.profile());
        var timeout = min(request.timeout(), entry.description().maxTimeout());
        var prompt = new Prompt(List.of(new SystemMessage(request.systemPrompt()), new UserMessage(request.userPrompt())),
                ChatModelFactory.requestOptions(entry.profile(), request.maxOutputTokens()));
        var started = clock.instant();
        var future = executor.submit(() -> entry.chatModel().call(prompt));
        ChatResponse response;
        try {
            response = future.get(timeout.toMillis(), TimeUnit.MILLISECONDS);
        } catch (TimeoutException e) {
            future.cancel(true);
            throw new ModelUnavailableException("Model profile [%s] did not answer within %s".formatted(request.profile(), timeout), e);
        } catch (InterruptedException e) {
            future.cancel(true);
            Thread.currentThread().interrupt();
            throw new ModelUnavailableException("Interrupted while waiting for model profile [%s]".formatted(request.profile()), e);
        } catch (ExecutionException e) {
            var cause = e.getCause() == null ? e : e.getCause();
            throw new ModelUnavailableException("Model profile [%s] failed: %s: %s".formatted(request.profile(),
                    cause.getClass().getSimpleName(), cause.getMessage()), cause);
        }
        var duration = Duration.between(started, clock.instant());
        var text = text(response);
        var usage = usage(response, request, text);
        var pricing = entry.description().pricing();
        var model = response != null && response.getMetadata() != null && response.getMetadata().getModel() != null
                && !response.getMetadata().getModel().isBlank()
                ? response.getMetadata().getModel()
                : entry.description().model();
        LOGGER.debug("Model profile [{}] answered in [{}] ms, tokens in/out [{}/{}]", request.profile(),
                duration.toMillis(), usage.inputTokens(), usage.outputTokens());
        return new ModelResponse(text, request.profile(), entry.description().provider(), model, usage,
                pricing.cost(usage), pricing.currency(), duration);
    }

    private static String text(ChatResponse response) {
        if (response == null || response.getResult() == null || response.getResult().getOutput() == null) {
            return "";
        }
        var text = response.getResult().getOutput().getText();
        return text == null ? "" : text;
    }

    private static TokenUsage usage(ChatResponse response, ModelRequest request, String text) {
        var usage = response == null || response.getMetadata() == null ? null : response.getMetadata().getUsage();
        var input = usage == null ? null : usage.getPromptTokens();
        var output = usage == null ? null : usage.getCompletionTokens();
        if (input != null && output != null && (input > 0 || output > 0)) {
            return new TokenUsage(input, output, false);
        }
        // Provider did not report the usage: estimate it, so that cost accounting stays conservative
        return new TokenUsage(TokenUsage.estimateTokens(request.systemPrompt()) + TokenUsage.estimateTokens(request.userPrompt()),
                TokenUsage.estimateTokens(text), true);
    }

    private Entry entry(String name) {
        var entry = entries.get(name);
        if (entry == null) {
            throw new UnknownModelProfileException(name);
        }
        return entry;
    }

    private static Duration min(Duration a, Duration b) {
        return a.compareTo(b) <= 0 ? a : b;
    }

    @Override
    public void close() {
        executor.shutdownNow();
    }

    private record Entry(ModelProfile description, ModelsProperties.Profile profile, ChatModel chatModel) {
    }
}
