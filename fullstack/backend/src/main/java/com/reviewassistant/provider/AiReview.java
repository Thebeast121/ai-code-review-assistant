package com.reviewassistant.provider;

import com.fasterxml.jackson.annotation.JsonPropertyDescription;
import java.util.List;

/** The reply we ask for. Both SDKs turn this class into a JSON schema that the model must follow. */
public record AiReview(
        @JsonPropertyDescription("Two or three sentences: what the code does and the overall verdict.")
        String summary,
        @JsonPropertyDescription("Every real problem found. Empty if the code is sound.")
        List<AiProblem> problems,
        @JsonPropertyDescription("The complete corrected file, ready to paste over the original, with no line numbers "
                + "and no Markdown fences. The original code unchanged if there are no problems.")
        String fixedCode) {

    public record AiProblem(
            @JsonPropertyDescription("Line number from the numbered margin.")
            int line,
            Severity severity,
            @JsonPropertyDescription("The defect in under 12 words.")
            String title,
            @JsonPropertyDescription("What triggers the problem and what goes wrong.")
            String explanation,
            @JsonPropertyDescription("How to fix it.")
            String solution) {
    }
}
