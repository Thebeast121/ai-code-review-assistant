package com.reviewassistant.review;

import com.reviewassistant.provider.ProviderException;
import com.reviewassistant.review.ReviewService.InvalidRequestException;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** The REST API that the React page calls. */
@RestController
@RequestMapping("/api")
class ReviewController {

    private static final Logger log = LoggerFactory.getLogger(ReviewController.class);

    record ReviewRequest(String provider, String fileName, String code) {
    }

    record ProviderInfo(String id, String label, boolean configured) {
    }

    record ErrorResponse(String error) {
    }

    private final ReviewService service;
    private final ReviewRepository repository;

    ReviewController(ReviewService service, ReviewRepository repository) {
        this.service = service;
        this.repository = repository;
    }

    @GetMapping("/providers")
    List<ProviderInfo> providers() {
        return service.providers().stream()
                .map(p -> new ProviderInfo(p.id(), p.label(), p.isConfigured()))
                .toList();
    }

    @PostMapping("/reviews")
    @ResponseStatus(HttpStatus.CREATED)
    Review create(@RequestBody ReviewRequest request) {
        return service.review(request.provider(), request.fileName(), request.code());
    }

    @GetMapping("/reviews")
    List<Review.Summary> list() {
        return repository.findRecent();
    }

    @GetMapping("/reviews/{id}")
    ResponseEntity<?> get(@PathVariable long id) {
        return repository.findById(id).<ResponseEntity<?>>map(ResponseEntity::ok).orElseGet(this::notFound);
    }

    @DeleteMapping("/reviews/{id}")
    ResponseEntity<?> delete(@PathVariable long id) {
        return repository.delete(id) ? ResponseEntity.noContent().build() : notFound();
    }

    private ResponseEntity<?> notFound() {
        return ResponseEntity.status(HttpStatus.NOT_FOUND).body(new ErrorResponse("That review no longer exists."));
    }

    @ExceptionHandler
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    ErrorResponse invalid(InvalidRequestException e) {
        return new ErrorResponse(e.getMessage());
    }

    @ExceptionHandler
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    ErrorResponse unreadable(HttpMessageNotReadableException e) {
        return new ErrorResponse("The request could not be read.");
    }

    @ExceptionHandler
    @ResponseStatus(HttpStatus.BAD_GATEWAY)
    ErrorResponse providerFailed(ProviderException e) {
        log.warn("Review failed: {}", e.getMessage());
        return new ErrorResponse(e.getMessage());
    }
}
