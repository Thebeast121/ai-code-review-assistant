package com.reviewassistant.provider;

import com.anthropic.client.AnthropicClient;
import com.anthropic.client.okhttp.AnthropicOkHttpClient;
import com.anthropic.core.http.StreamResponse;
import com.anthropic.errors.AnthropicException;
import com.anthropic.errors.AnthropicInvalidDataException;
import com.anthropic.errors.AnthropicIoException;
import com.anthropic.errors.AnthropicServiceException;
import com.anthropic.helpers.BetaMessageAccumulator;
import com.anthropic.models.beta.AnthropicBeta;
import com.anthropic.models.beta.messages.BetaOutputConfig;
import com.anthropic.models.beta.messages.BetaRawMessageStreamEvent;
import com.anthropic.models.beta.messages.BetaStopReason;
import com.anthropic.models.beta.messages.MessageCreateParams;
import com.anthropic.models.beta.messages.StructuredMessage;
import java.util.Optional;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;

@Component
@Order(1)
class ClaudeProvider implements ReviewProvider {

    private final String model;
    private final AnthropicClient client;

    ClaudeProvider(
            @Value("${ai.anthropic.api-key}") String apiKey,
            @Value("${ai.anthropic.base-url}") String baseUrl,
            @Value("${ai.anthropic.model}") String model) {
        this.model = model;
        this.client = apiKey.isBlank() ? null : AnthropicOkHttpClient.builder()
                .apiKey(apiKey.strip())
                .baseUrl(Optional.of(baseUrl).filter(url -> !url.isBlank()))
                .build();
    }

    @Override
    public String id() {
        return "claude";
    }

    @Override
    public String label() {
        return "Claude";
    }

    @Override
    public boolean isConfigured() {
        return client != null;
    }

    @Override
    public ProviderResult review(String fileName, String code) {
        var params = MessageCreateParams.builder()
                .model(model)
                .maxTokens(ReviewPrompt.MAX_OUTPUT_TOKENS)
                .system(ReviewPrompt.SYSTEM)
                .addUserMessage(ReviewPrompt.user(fileName, code))
                // If a safety check declines the request, let the API retry it on another Claude model.
                .addBeta(AnthropicBeta.SERVER_SIDE_FALLBACK_2026_07_01)
                .fallbacksDefault()
                .outputConfig(AiReview.class, BetaOutputConfig.Effort.HIGH)
                .build();

        // Streaming keeps the connection alive during a long review.
        BetaMessageAccumulator accumulator = BetaMessageAccumulator.create();
        try (StreamResponse<BetaRawMessageStreamEvent> stream = client.beta().messages().createStreaming(params)) {
            stream.stream().forEach(accumulator::accumulate);
            return read(accumulator.message(AiReview.class));
        } catch (AnthropicServiceException e) {
            throw ProviderException.forStatus(label(), e.statusCode(), e);
        } catch (AnthropicIoException e) {
            throw new ProviderException("Could not reach Claude. Check the internet connection.", e);
        } catch (AnthropicInvalidDataException e) {
            throw new ProviderException("Claude's reply could not be read. Try again.", e);
        } catch (AnthropicException e) {
            throw new ProviderException("The request to Claude failed. Try again.", e);
        }
    }

    private ProviderResult read(StructuredMessage<AiReview> message) {
        BetaStopReason stopReason = message.stopReason().orElse(null);
        if (BetaStopReason.REFUSAL.equals(stopReason)) {
            throw new ProviderException("Claude declined to review this code.");
        }
        if (BetaStopReason.MAX_TOKENS.equals(stopReason)) {
            throw new ProviderException("The review was too long to finish. Try a smaller file.");
        }
        // The last text block is the complete answer, even if a fallback model took over.
        AiReview review = message.content().stream()
                .flatMap(block -> block.text().stream())
                .reduce((first, second) -> second)
                .orElseThrow(() -> new ProviderException("Claude sent an empty reply. Try again."))
                .text();
        return new ProviderResult(review, message.model().asString());
    }
}
