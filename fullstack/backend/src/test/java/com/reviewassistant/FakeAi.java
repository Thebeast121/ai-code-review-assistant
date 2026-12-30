package com.reviewassistant;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executors;
import tools.jackson.databind.json.JsonMapper;

/** Stands in for both AI services, so the tests run the real SDKs with no keys and no cost. */
class FakeAi {

    static final String GOOD_REPLY = """
            {"summary": "Computes an average.",
             "problems": [
               {"line": 99, "severity": "LOW", "title": "Off the end", "explanation": "e", "solution": "s"},
               {"line": 2, "severity": "HIGH", "title": "Division by zero",
                "explanation": "An empty list has length 0.", "solution": "Return early."}],
             "fixedCode": "def average(v):\\n    return sum(v) / len(v) if v else 0\\n"}""";

    private static final JsonMapper JSON = JsonMapper.builder().build();

    final List<String> requests = new CopyOnWriteArrayList<>();
    volatile String reply;
    volatile int status;
    volatile String claudeStopReason;
    private final HttpServer server;

    FakeAi() {
        try {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
        server.createContext("/v1/messages", exchange -> answer(exchange, "text/event-stream", claudeEvents()));
        server.createContext("/v1/responses", exchange -> answer(exchange, "application/json", openAiResponse()));
        server.setExecutor(Executors.newCachedThreadPool(task -> {
            Thread thread = new Thread(task);
            thread.setDaemon(true);
            return thread;
        }));
        server.start();
        reset();
    }

    void reset() {
        requests.clear();
        reply = GOOD_REPLY;
        status = 200;
        claudeStopReason = "end_turn";
    }

    String url() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    private void answer(HttpExchange exchange, String type, String body) throws IOException {
        requests.add(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
        if (status != 200) {
            type = "application/json";
            body = "{\"type\":\"error\",\"error\":{\"type\":\"authentication_error\",\"message\":\"fake failure\"}}";
        }
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", type);
        exchange.sendResponseHeaders(status, bytes.length);
        exchange.getResponseBody().write(bytes);
        exchange.close();
    }

    private String claudeEvents() {
        StringBuilder events = new StringBuilder();
        for (Map<String, Object> event : List.<Map<String, Object>>of(
                Map.of("type", "message_start", "message", JSON.readValue("""
                        {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                         "content": [], "stop_reason": null, "stop_sequence": null,
                         "usage": {"input_tokens": 10, "output_tokens": 1}}""", Map.class)),
                Map.of("type", "content_block_start", "index", 0, "content_block", Map.of("type", "text", "text", "")),
                Map.of("type", "content_block_delta", "index", 0, "delta", Map.of("type", "text_delta", "text", reply)),
                Map.of("type", "content_block_stop", "index", 0),
                Map.of("type", "message_delta", "delta", Map.of("stop_reason", claudeStopReason),
                        "usage", Map.of("output_tokens", 20)),
                Map.of("type", "message_stop"))) {
            events.append("event: ").append(event.get("type")).append("\ndata: ")
                    .append(JSON.writeValueAsString(event)).append("\n\n");
        }
        return events.toString();
    }

    private String openAiResponse() {
        return JSON.writeValueAsString(Map.of(
                "id", "resp_1", "object", "response", "created_at", 1, "status", "completed", "model", "gpt-6.3-astra",
                "output", List.of(Map.of(
                        "type", "message", "id", "m1", "role", "assistant", "status", "completed",
                        "content", List.of(Map.of("type", "output_text", "text", reply, "annotations", List.of()))))));
    }
}
