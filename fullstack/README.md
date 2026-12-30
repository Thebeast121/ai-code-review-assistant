# Code review assistant (Java, React, MySQL)

Paste in code, choose Claude or OpenAI, and get back the problems, how to fix each one, and the full fixed file.
Every review is saved so you can open it again.

## Run it

You need Docker Desktop running, and an API key for at least one service:

- Claude: [platform.claude.com](https://platform.claude.com)
- OpenAI: [platform.openai.com](https://platform.openai.com)

In this folder:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

It asks for the keys, starts everything, and opens `http://localhost:3000`. The keys are never written to a file,
so you enter them each time you start it.

Stop it with `docker compose down`. Your reviews are kept. Adding `-v` to that command deletes them.

## How it works

1. **React** sends your code to Spring Boot (`frontend/src/api.js`).
2. **Spring Boot** checks it and passes it to the AI you chose (`ReviewService.java`).
3. The **AI** sends back the problems, solutions and fixed code.
4. Spring Boot saves the review in **MySQL** (`ReviewRepository.java`).
5. Spring Boot sends the result to React, which shows it (`ReviewResult.jsx`).

Switching between Claude and OpenAI works through one interface, `ReviewProvider.java`. `ClaudeProvider` and
`OpenAiProvider` both implement it, and nothing else in the app knows which one is in use.

| Request | What it does |
| --- | --- |
| `GET /api/providers` | Lists the AI services, and whether each has a key |
| `POST /api/reviews` | Reviews code and saves the result |
| `GET /api/reviews` | Lists the newest 100 reviews |
| `GET /api/reviews/{id}` | Opens one review |
| `DELETE /api/reviews/{id}` | Deletes one review |

## Look inside the database

The tables are defined in `backend/src/main/resources/db/migration/V1__create_reviews.sql`. While the app is running:

```powershell
docker compose exec db mysql -ureviewer -previewer reviews
```

Then try some SQL:

```sql
SELECT id, file_name, provider, created_at FROM reviews;

SELECT r.file_name, p.severity, p.title
FROM reviews r
JOIN problems p ON p.review_id = r.id
WHERE p.severity = 'HIGH';
```

## Test it

```powershell
docker compose --profile test run --rm test
```

The tests use a throwaway MySQL database and a stand-in for both AI services, so they need no keys and cost nothing.

## Good to know

- Your code goes to the service you choose, and that account pays for the review. Don't paste in passwords or keys.
- Only this computer can open the app. It has no logins, so don't put it on the internet as it is.
- To use other models, set `CLAUDE_MODEL` or `OPENAI_MODEL` before starting.
