package com.reviewassistant.review;

import com.reviewassistant.provider.Severity;
import com.reviewassistant.review.Review.Problem;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

/** All the SQL in the app. Values go in as :parameters, never by joining text, which prevents SQL injection. */
@Repository
public class ReviewRepository {

    private final JdbcClient jdbc;

    ReviewRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    /** Saves the review and its problems together: either all of it is saved, or none. */
    @Transactional
    public long save(Review review) {
        var key = new GeneratedKeyHolder();
        jdbc.sql("""
                INSERT INTO reviews (file_name, provider, model, summary, original_code, fixed_code, created_at)
                VALUES (:fileName, :provider, :model, :summary, :originalCode, :fixedCode, :createdAt)
                """)
                .param("fileName", review.fileName())
                .param("provider", review.provider())
                .param("model", review.model())
                .param("summary", review.summary())
                .param("originalCode", review.originalCode())
                .param("fixedCode", review.fixedCode())
                .param("createdAt", LocalDateTime.ofInstant(review.createdAt(), ZoneOffset.UTC))
                .update(key);
        long id = key.getKey().longValue();

        for (Problem problem : review.problems()) {
            jdbc.sql("""
                    INSERT INTO problems (review_id, line_number, severity, title, explanation, solution)
                    VALUES (:reviewId, :line, :severity, :title, :explanation, :solution)
                    """)
                    .param("reviewId", id)
                    .param("line", problem.line())
                    .param("severity", problem.severity().name())
                    .param("title", problem.title())
                    .param("explanation", problem.explanation())
                    .param("solution", problem.solution())
                    .update();
        }
        return id;
    }

    /** The newest 100 reviews, with a count of each one's problems. */
    public List<Review.Summary> findRecent() {
        return jdbc.sql("""
                SELECT r.id, r.file_name, r.provider, r.created_at, COUNT(p.id) AS problem_count
                FROM reviews r
                LEFT JOIN problems p ON p.review_id = r.id
                GROUP BY r.id, r.file_name, r.provider, r.created_at
                ORDER BY r.created_at DESC, r.id DESC
                LIMIT 100
                """)
                .query((row, n) -> new Review.Summary(
                        row.getLong("id"), row.getString("file_name"), row.getString("provider"),
                        createdAt(row), row.getInt("problem_count")))
                .list();
    }

    public Optional<Review> findById(long id) {
        List<Problem> problems = jdbc.sql("""
                SELECT line_number, severity, title, explanation, solution
                FROM problems WHERE review_id = :id ORDER BY id
                """)
                .param("id", id)
                .query((row, n) -> new Problem(
                        row.getObject("line_number", Integer.class), Severity.valueOf(row.getString("severity")),
                        row.getString("title"), row.getString("explanation"), row.getString("solution")))
                .list();
        return jdbc.sql("SELECT * FROM reviews WHERE id = :id")
                .param("id", id)
                .query((row, n) -> new Review(
                        row.getLong("id"), row.getString("file_name"), row.getString("provider"),
                        row.getString("model"), row.getString("summary"), row.getString("original_code"),
                        row.getString("fixed_code"), createdAt(row), problems))
                .optional();
    }

    /** Deletes a review. Its problems go too, through ON DELETE CASCADE. */
    public boolean delete(long id) {
        return jdbc.sql("DELETE FROM reviews WHERE id = :id").param("id", id).update() > 0;
    }

    private static Instant createdAt(ResultSet row) throws SQLException {
        return row.getObject("created_at", LocalDateTime.class).toInstant(ZoneOffset.UTC);
    }
}
