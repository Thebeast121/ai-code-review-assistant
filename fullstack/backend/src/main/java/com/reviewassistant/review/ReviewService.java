package com.reviewassistant.review;

import com.reviewassistant.provider.AiReview;
import com.reviewassistant.provider.ProviderException;
import com.reviewassistant.provider.ProviderResult;
import com.reviewassistant.provider.ReviewProvider;
import com.reviewassistant.provider.Severity;
import com.reviewassistant.review.Review.Problem;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Comparator;
import java.util.List;
import org.springframework.stereotype.Service;

/** Runs a review: check the input, ask the chosen AI, save the result. */
@Service
public class ReviewService {

    static final int MAX_CODE_LENGTH = 100_000;

    private final List<ReviewProvider> providers;
    private final ReviewRepository repository;

    /** Spring passes in every class that implements ReviewProvider, so a new one needs no change here. */
    ReviewService(List<ReviewProvider> providers, ReviewRepository repository) {
        this.providers = providers;
        this.repository = repository;
    }

    public List<ReviewProvider> providers() {
        return providers;
    }

    public Review review(String providerId, String fileName, String code) {
        if (code == null || code.isBlank()) {
            throw new InvalidRequestException("Paste some code to review.");
        }
        if (code.length() > MAX_CODE_LENGTH) {
            throw new InvalidRequestException("That file is too long. The limit is 100,000 characters.");
        }
        String name = fileName == null || fileName.isBlank() ? "pasted-code" : fileName.strip();
        if (name.length() > 255) {
            throw new InvalidRequestException("That file name is too long.");
        }
        ReviewProvider provider = providers.stream()
                .filter(p -> p.id().equals(providerId))
                .findFirst()
                .orElseThrow(() -> new InvalidRequestException("Choose Claude or OpenAI."));
        if (!provider.isConfigured()) {
            throw new InvalidRequestException(provider.label() + " has no API key. Add one and start the app again.");
        }

        String source = code.replace("\r\n", "\n");
        ProviderResult result = provider.review(name, source);
        AiReview ai = result.review();
        if (ai == null || ai.summary() == null || ai.problems() == null || ai.fixedCode() == null) {
            throw new ProviderException(provider.label() + " sent an incomplete reply. Try again.");
        }

        int lineCount = source.split("\n", -1).length;
        List<Problem> problems = ai.problems().stream()
                .map(p -> new Problem(
                        p.line() >= 1 && p.line() <= lineCount ? p.line() : null,
                        p.severity() == null ? Severity.MEDIUM : p.severity(),
                        shorten(p.title()), p.explanation(), p.solution()))
                .sorted(Comparator.comparing(Problem::severity)
                        .thenComparing(Problem::line, Comparator.nullsLast(Comparator.naturalOrder())))
                .toList();

        Instant now = Instant.now().truncatedTo(ChronoUnit.MILLIS);
        long id = repository.save(new Review(
                null, name, provider.id(), result.model(), ai.summary(), source, ai.fixedCode(), now, problems));
        return new Review(
                id, name, provider.id(), result.model(), ai.summary(), source, ai.fixedCode(), now, problems);
    }

    private static String shorten(String title) {
        return title.length() <= 500 ? title : title.substring(0, 497) + "...";
    }

    /** Something the user can correct. The message is shown to them. */
    public static class InvalidRequestException extends RuntimeException {
        InvalidRequestException(String message) {
            super(message);
        }
    }
}
