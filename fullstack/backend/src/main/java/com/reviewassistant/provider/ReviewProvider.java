package com.reviewassistant.provider;

/** An AI service that can review code. The rest of the app only ever sees this interface. */
public interface ReviewProvider {

    /** Short name used in requests and saved with each review, such as "claude". */
    String id();

    /** Name shown to people. */
    String label();

    /** Whether an API key has been set for this provider. */
    boolean isConfigured();

    /** Sends the code for review. Throws {@link ProviderException} if that fails. */
    ProviderResult review(String fileName, String code);
}
