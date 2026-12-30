-- One row per review.
CREATE TABLE reviews (
    id            BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    file_name     VARCHAR(255) NOT NULL,
    provider      VARCHAR(20)  NOT NULL,
    model         VARCHAR(100) NOT NULL,
    summary       MEDIUMTEXT   NOT NULL,
    original_code MEDIUMTEXT   NOT NULL,
    fixed_code    MEDIUMTEXT   NOT NULL,
    created_at    DATETIME(3)  NOT NULL,
    INDEX idx_reviews_created_at (created_at)
);

-- One row per problem. A review can have many, so each points back at its review.
CREATE TABLE problems (
    id          BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
    review_id   BIGINT       NOT NULL,
    line_number INT          NULL,
    severity    VARCHAR(20)  NOT NULL,
    title       VARCHAR(500) NOT NULL,
    explanation MEDIUMTEXT   NOT NULL,
    solution    MEDIUMTEXT   NOT NULL,
    CONSTRAINT fk_problems_review FOREIGN KEY (review_id) REFERENCES reviews (id) ON DELETE CASCADE
);
