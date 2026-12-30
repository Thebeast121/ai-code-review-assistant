package com.reviewassistant;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Runs the whole backend against a real MySQL database and a stand-in for the AI services. */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class ReviewApiTest {

    private static final FakeAi AI = new FakeAi();
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final String CODE = "def average(v):\n    return sum(v) / len(v)\n";

    @DynamicPropertySource
    static void settings(DynamicPropertyRegistry registry) {
        registry.add("ai.anthropic.api-key", () -> "test-key");
        registry.add("ai.anthropic.base-url", AI::url);
        registry.add("ai.openai.api-key", () -> "test-key");
        registry.add("ai.openai.base-url", () -> AI.url() + "/v1");
    }

    @LocalServerPort
    int port;

    @Autowired
    JdbcClient jdbc;

    private final HttpClient http = HttpClient.newHttpClient();

    record Reply(int status, JsonNode body) {
    }

    @BeforeEach
    void clean() {
        AI.reset();
        jdbc.sql("DELETE FROM reviews").update();
    }

    private Reply call(String method, String path, Object body) throws Exception {
        var publisher = body == null ? HttpRequest.BodyPublishers.noBody()
                : HttpRequest.BodyPublishers.ofString(body instanceof String s ? s : JSON.writeValueAsString(body));
        var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/api" + path))
                .header("Content-Type", "application/json").method(method, publisher).build();
        var response = http.send(request, HttpResponse.BodyHandlers.ofString());
        return new Reply(response.statusCode(), response.body().isEmpty() ? null : JSON.readTree(response.body()));
    }

    private Reply review(String provider, String code) throws Exception {
        return call("POST", "/reviews", Map.of("provider", provider, "fileName", "app.py", "code", code));
    }

    @ParameterizedTest
    @CsvSource({"claude, claude-opus-5-5", "openai, gpt-6.3-astra"})
    void eitherProviderReviewsAndTheResultIsSaved(String provider, String model) throws Exception {
        Reply created = review(provider, CODE);

        assertThat(created.status()).isEqualTo(201);
        JsonNode review = created.body();
        assertThat(review.get("provider").asString()).isEqualTo(provider);
        assertThat(review.get("model").asString()).isEqualTo(model);
        assertThat(review.get("fixedCode").asString()).contains("if v else 0");
        // Worst first, and a line number that isn't in the file is dropped.
        assertThat(review.at("/problems/0/title").asString()).isEqualTo("Division by zero");
        assertThat(review.at("/problems/0/line").asInt()).isEqualTo(2);
        assertThat(review.at("/problems/1/line").isNull()).isTrue();

        Reply saved = call("GET", "/reviews/" + review.get("id").asLong(), null);
        assertThat(saved.body()).isEqualTo(review);

        String sent = AI.requests.getFirst();
        assertThat(sent).contains("    2 |     return sum(v) / len(v)").contains("\"" + model + "\"");
    }

    @Test
    void historyListsNewestFirstAndDeleteRemovesTheProblemsToo() throws Exception {
        long first = review("claude", CODE).body().get("id").asLong();
        long second = review("openai", CODE).body().get("id").asLong();

        JsonNode history = call("GET", "/reviews", null).body();
        assertThat(history.at("/0/id").asLong()).isEqualTo(second);
        assertThat(history.at("/0/problemCount").asInt()).isEqualTo(2);

        assertThat(call("DELETE", "/reviews/" + first, null).status()).isEqualTo(204);
        assertThat(call("GET", "/reviews/" + first, null).status()).isEqualTo(404);
        assertThat(call("DELETE", "/reviews/" + first, null).status()).isEqualTo(404);
        assertThat(jdbc.sql("SELECT COUNT(*) FROM problems WHERE review_id = ?").param(first)
                .query(Integer.class).single()).isZero();
    }

    @Test
    void codeThatLooksLikeSqlIsStoredAsText() throws Exception {
        String hostile = "'); DROP TABLE problems; -- \uD83D\uDE00 é";
        long id = review("claude", hostile).body().get("id").asLong();
        assertThat(call("GET", "/reviews/" + id, null).body().get("originalCode").asString()).isEqualTo(hostile);
    }

    @Test
    void badRequestsAreRefusedBeforeAnythingIsSent() throws Exception {
        assertThat(review("claude", "  ").status()).isEqualTo(400);
        assertThat(review("claude", "x".repeat(100_001)).status()).isEqualTo(400);
        assertThat(review("gemini", CODE).body().get("error").asString()).isEqualTo("Choose Claude or OpenAI.");
        assertThat(call("POST", "/reviews", "not json").status()).isEqualTo(400);
        assertThat(AI.requests).isEmpty();
    }

    @ParameterizedTest
    @ValueSource(strings = {"claude", "openai"})
    void providerFailuresAreExplainedAndNothingIsSaved(String provider) throws Exception {
        AI.status = 401;
        Reply rejected = review(provider, CODE);
        assertThat(rejected.status()).isEqualTo(502);
        assertThat(rejected.body().get("error").asString()).contains("rejected the API key");

        AI.reset();
        AI.reply = "not json";
        assertThat(review(provider, CODE).status()).isEqualTo(502);
        assertThat(call("GET", "/reviews", null).body()).isEmpty();
    }

    @ParameterizedTest
    @CsvSource({"refusal, declined", "max_tokens, too long"})
    void claudeStoppingEarlyIsExplained(String stopReason, String message) throws Exception {
        AI.claudeStopReason = stopReason;
        assertThat(review("claude", CODE).body().get("error").asString()).contains(message);
    }

    @Test
    void providersAreListedWithoutTheirKeys() throws Exception {
        JsonNode providers = call("GET", "/providers", null).body();
        assertThat(providers.toString()).isEqualTo(
                "[{\"id\":\"claude\",\"label\":\"Claude\",\"configured\":true},"
                        + "{\"id\":\"openai\",\"label\":\"OpenAI\",\"configured\":true}]");
    }
}
