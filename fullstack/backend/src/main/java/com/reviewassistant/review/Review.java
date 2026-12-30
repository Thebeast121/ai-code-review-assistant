package com.reviewassistant.review;

import com.reviewassistant.provider.Severity;
import java.time.Instant;
import java.util.List;

/** A saved review with everything in it. */
public record Review(
        Long id, String fileName, String provider, String model, String summary,
        String originalCode, String fixedCode, Instant createdAt, List<Problem> problems) {

    /** One problem. {@code line} is null when the model named a line that isn't in the file. */
    public record Problem(Integer line, Severity severity, String title, String explanation, String solution) {
    }

    /** One entry in the history list. */
    public record Summary(Long id, String fileName, String provider, Instant createdAt, int problemCount) {
    }
}
