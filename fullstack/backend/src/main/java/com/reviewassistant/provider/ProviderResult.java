package com.reviewassistant.provider;

/** A review, and the model that wrote it. */
public record ProviderResult(AiReview review, String model) {
}
