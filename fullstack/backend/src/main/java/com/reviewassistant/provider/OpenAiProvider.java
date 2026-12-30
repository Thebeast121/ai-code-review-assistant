package com.reviewassistant.provider;

import com.openai.client.OpenAIClient;
import com.openai.client.okhttp.OpenAIOkHttpClient;
import com.openai.errors.OpenAIException;
import com.openai.errors.OpenAIInvalidDataException;
import com.openai.errors.OpenAIIoException;
import com.openai.errors.OpenAIServiceException;
import com.openai.models.responses.ResponseCreateParams;
import com.openai.models.responses.ResponseStatus;
import com.openai.models.responses.StructuredResponse;
import java.util.List;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;

@Component
@Order(2)
class OpenAiProvider implements ReviewProvider {

    private final String model;
    private final OpenAIClient client;

    OpenAiProvider(
            @Value("${ai.openai.api-key}") String apiKey,
            @Value("${ai.openai.base-url}") String baseUrl,
            @Value("${ai.openai.model}") String model) {
        this.model = model;
        if (apiKey.isBlank()) {
            this.client = null;
        } else {
            var builder = OpenAIOkHttpClient.builder().apiKey(apiKey.strip());
            if (!baseUrl.isBlank()) {
                builder.baseUrl(baseUrl);
            }
            this.client = builder.build();
        }
    }

    @Override
    public String id() {
        return "openai";
    }

    @Override
    public String label() {
        return "OpenAI";
    }

    @Override
    public boolean isConfigured() {
        return client != null;
    }

    @Override
    public ProviderResult review(String fileName, String code) {
        var params = ResponseCreateParams.builder()
                .model(model)
                .instructions(ReviewPrompt.SYSTEM)
                .input(ReviewPrompt.user(fileName, code))
                .maxOutputTokens(ReviewPrompt.MAX_OUTPUT_TOKENS)
                .store(false) // don't keep the code on OpenAI's side for later retrieval
                .text(AiReview.class)
                .build();
        try {
            return read(client.responses().create(params));
        } catch (OpenAIServiceException e) {
            throw ProviderException.forStatus(label(), e.statusCode(), e);
        } catch (OpenAIIoException e) {
            throw new ProviderException("Could not reach OpenAI. Check the internet connection.", e);
        } catch (OpenAIInvalidDataException e) {
            throw new ProviderException("OpenAI's reply could not be read. Try again.", e);
        } catch (OpenAIException e) {
            throw new ProviderException("The request to OpenAI failed. Try again.", e);
        }
    }

    private ProviderResult read(StructuredResponse<AiReview> response) {
        ResponseStatus status = response.status().orElse(null);
        if (ResponseStatus.INCOMPLETE.equals(status)) {
            throw new ProviderException("The review was cut short. Try a smaller file.");
        }
        var parts = response.output().orElse(List.of()).stream()
                .flatMap(item -> item.message().stream())
                .flatMap(message -> message.content().orElse(List.of()).stream())
                .toList();
        if (parts.stream().anyMatch(part -> part.refusal().isPresent())) {
            throw new ProviderException("OpenAI declined to review this code.");
        }
        AiReview review = parts.stream()
                .flatMap(part -> part.outputText().stream())
                .findFirst()
                .orElseThrow(() -> new ProviderException("OpenAI sent an empty reply. Try again."));
        return new ProviderResult(review, model);
    }
}
