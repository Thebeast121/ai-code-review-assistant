package com.reviewassistant.provider;

/** An AI service could not complete a review. The message is written for the user. */
public class ProviderException extends RuntimeException {

    public ProviderException(String message) {
        super(message);
    }

    public ProviderException(String message, Throwable cause) {
        super(message, cause);
    }

    /** Explains a failed request. Both services use the same HTTP status codes. */
    static ProviderException forStatus(String label, int status, Throwable cause) {
        return new ProviderException(switch (status) {
            case 401 -> label + " rejected the API key. Check it and start the app again.";
            case 402 -> label + " needs credit on the account. Add some under Billing.";
            case 403 -> label + " says this API key isn't allowed to make the request.";
            case 404 -> label + " doesn't recognise the model name in the settings.";
            case 429 -> label + " is limiting requests, or the account is out of credit. Try again in a minute.";
            default -> label + " returned an error (" + status + "): " + cause.getMessage();
        }, cause);
    }
}
