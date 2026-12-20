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

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * Local fake of an OpenAI compatible chat completions API with scripted answers. Lets the integration tests run the
 * complete AI path (Spring AI client, agent runtime, process) without network access and without cost.
 */
final class FakeModelServer implements AutoCloseable {

    /** A scripted answer: HTTP status and assistant message content. */
    record Answer(int status, String content) {
    }

    private static final JsonMapper JSON = JsonMapper.builder().build();
    private final HttpServer server;
    private final Deque<Answer> answers = new ArrayDeque<>();
    private final List<String> requestBodies = new CopyOnWriteArrayList<>();
    private final List<String> authorizationHeaders = new CopyOnWriteArrayList<>();
    private volatile Answer fallback = new Answer(503, "no answer scripted");

    FakeModelServer() {
        try {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
        server.createContext("/v1/chat/completions", this::handle);
        server.start();
    }

    private void handle(HttpExchange exchange) throws IOException {
        requestBodies.add(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
        authorizationHeaders.add(exchange.getRequestHeaders().getFirst("Authorization"));
        Answer answer;
        synchronized (answers) {
            answer = answers.isEmpty() ? fallback : answers.poll();
        }
        String body;
        if (answer.status() == 200) {
            body = JSON.writeValueAsString(Map.of(
                    "id", "chatcmpl-it", "object", "chat.completion", "created", 1_700_000_000, "model", "fake-analyst-1",
                    "choices", List.of(Map.of("index", 0, "finish_reason", "stop",
                            "message", Map.of("role", "assistant", "content", answer.content()))),
                    "usage", Map.of("prompt_tokens", 1_200, "completion_tokens", 300, "total_tokens", 1_500)));
        } else {
            body = JSON.writeValueAsString(Map.of("error", Map.of("message", answer.content(), "type", "server_error")));
        }
        var bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", "application/json");
        exchange.sendResponseHeaders(answer.status(), bytes.length);
        try (var out = exchange.getResponseBody()) {
            out.write(bytes);
        }
    }

    void reset() {
        synchronized (answers) {
            answers.clear();
        }
        requestBodies.clear();
        authorizationHeaders.clear();
        fallback = new Answer(503, "no answer scripted");
    }

    void enqueue(Answer... scripted) {
        synchronized (answers) {
            answers.addAll(List.of(scripted));
        }
    }

    void answerAlways(Answer answer) {
        fallback = answer;
    }

    List<String> requestBodies() {
        return requestBodies;
    }

    List<String> authorizationHeaders() {
        return authorizationHeaders;
    }

    String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort() + "/v1";
    }

    @Override
    public void close() {
        server.stop(0);
    }
}
