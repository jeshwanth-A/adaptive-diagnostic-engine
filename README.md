# Adaptive Diagnostic Engine

Adaptive Diagnostic Engine is a clean FastAPI + MongoDB prototype for a 1D adaptive GRE-style diagnostic. It seeds a believable question bank, updates a student's ability after every answer with a simple IRT-style rule, chooses the next unanswered question closest to that ability, and optionally asks OpenAI for a final 3-step study plan.

## What it does

- stores GRE-style questions in MongoDB with difficulty, topic, tags, and correct answer metadata
- starts every student session at an ability of `0.5`
- runs a `10`-question adaptive diagnostic against a seed bank of `30` questions
- scores answers deterministically from MongoDB data
- stores response snapshots so the full user journey is easy to inspect later
- generates a short study plan only after the session is complete
- degrades gracefully when MongoDB is unavailable, `OPENAI_API_KEY` is missing, or the LLM returns malformed output

## Project shape

```text
adaptive-diagnostic-engine/
  app/
    main.py
    config.py
    db.py
    errors.py
    models/
    repositories/
    routers/
    schemas/
    services/
  data/
    questions.json
  scripts/
    seed_questions.py
  tests/
    test_api_routes.py
    test_adaptive_engine.py
    test_question_bank.py
    test_session_service.py
    test_study_plan_service.py
    test_validation_and_db.py
  .env.example
  .gitignore
  README.md
  requirements.txt
```

## Requirements

- Python `3.11+`
- MongoDB running locally, or another MongoDB instance reachable through `MONGO_URI`

## Setup

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Copy the example environment file and adjust values if needed:

```bash
copy .env.example .env
```

4. Seed the question bank:

```bash
python scripts/seed_questions.py --reset
```

5. Run the lightweight verification suite:

```bash
python -m unittest discover -s tests
```

6. Start the API:

```bash
uvicorn app.main:app --reload
```

The app will be available at `http://127.0.0.1:8000`, and interactive docs will be at `http://127.0.0.1:8000/docs`.

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `MONGO_URI` | MongoDB connection string | `mongodb://localhost:27017` |
| `MONGO_DB_NAME` | MongoDB database name | `adaptive_diagnostic_engine` |
| `QUESTION_COLLECTION` | question collection name | `questions` |
| `SESSION_COLLECTION` | session collection name | `user_sessions` |
| `MINIMUM_SEED_QUESTIONS` | minimum question count required to start sessions | `20` |
| `SESSION_QUESTION_LIMIT` | session length | `10` |
| `STARTING_ABILITY` | initial ability for every new session | `0.5` |
| `MIN_ABILITY` | lower bound for ability | `0.1` |
| `MAX_ABILITY` | upper bound for ability | `1.0` |
| `LEARNING_RATE` | adaptive update step size | `0.15` |
| `OPENAI_API_KEY` | enables the final study-plan feature | empty |
| `OPENAI_MODEL` | OpenAI model name | `gpt-4o-mini` |

## Adaptive algorithm

The engine uses a simple 1D IRT-style update. For the current ability `theta` and question difficulty `b`, it first computes the expected probability of a correct answer:

```text
p = 1 / (1 + exp(-(theta - b)))
```

Then it updates ability like this:

```text
if correct:
    theta = theta + k * (1 - p)
else:
    theta = theta - k * p

theta = clamp(theta, 0.1, 1.0)
```

With `k = 0.15`, the behavior is easy to explain:

- getting a harder question right pushes ability up more
- missing an easier question pulls ability down more
- the next question is the unanswered item with difficulty closest to the updated ability
- ties are broken by favoring topics the user has seen less often, which adds a little variety without hiding the adaptive behavior

This keeps the prototype believable and explainable without over-engineering it into a research-grade CAT system.

## Data model

### `questions`

```json
{
  "prompt": "GRE-style question text",
  "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
  "correct_answer": "B",
  "difficulty": 0.6,
  "topic": "Algebra",
  "tags": ["linear equations", "word problems"]
}
```

### `user_sessions`

```json
{
  "current_ability": 0.5,
  "question_ids": ["..."],
  "responses": [
    {
      "question_id": "...",
      "prompt": "Question text snapshot",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "selected_answer": "A",
      "correct_answer": "B",
      "is_correct": false,
      "difficulty": 0.6,
      "topic": "Algebra",
      "tags": ["linear equations"],
      "ability_before": 0.5,
      "ability_after": 0.42,
      "answered_at": "datetime"
    }
  ],
  "completed": false,
  "completion_reason": null,
  "final_study_plan": null,
  "study_plan_status": "not_generated",
  "study_plan_note": null,
  "version": 1,
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

The stored response snapshot makes demos and review easier because you can inspect exactly what the user saw, answered, and how ability moved at each step.

## API flow

### Endpoints

- `POST /sessions` - create a new adaptive session
- `GET /sessions/{session_id}/next-question` - fetch the next unanswered question closest to current ability
- `POST /sessions/{session_id}/submit-answer` - score the answer, update ability, and save the response snapshot
- `GET /sessions/{session_id}/results` - return the completed session summary and final study plan
- `GET /health` - report whether the API currently has a live MongoDB connection

### Example usage

Create a session:

```bash
curl -X POST http://127.0.0.1:8000/sessions
```

Fetch the next question:

```bash
curl http://127.0.0.1:8000/sessions/<session_id>/next-question
```

Submit an answer:

```bash
curl -X POST http://127.0.0.1:8000/sessions/<session_id>/submit-answer \
  -H "Content-Type: application/json" \
  -d '{"question_id":"<question_id>","selected_answer":"B"}'
```

Fetch results after the session reaches completion:

```bash
curl http://127.0.0.1:8000/sessions/<session_id>/results
```

## Results and reporting

The final results payload includes:

- final ability
- total correct, total incorrect, and accuracy
- hardest difficulty answered correctly
- missed-topic and weak-tag breakdowns
- completion reason
- the full stored response history with timestamps and ability movement

That makes the output more useful than a bare score and gives the reviewer an easy way to inspect the adaptive path.

## Study-plan behavior

- the LLM is used only after the session is complete
- the prompt includes final ability, hardest correct difficulty, missed topics, and weak tags
- if `OPENAI_API_KEY` is missing, the API still returns results with `study_plan_status` set to `unavailable`
- if the OpenAI request fails, the API still returns results with `study_plan_status` set to `error`
- if the LLM returns malformed output, the API returns a deterministic fallback 3-step plan with `study_plan_status` set to `fallback`

## Verification

The project includes lightweight tests that cover:

- question-bank size, uniqueness, topic spread, and difficulty spread
- adaptive-engine behavior, tie-breaking, clamping, and repeated ability movement
- session-service flow, duplicate-answer blocking, and question-bank exhaustion
- request validation and degraded database behavior
- FastAPI route behavior for create-session, next-question, submit-answer, results, and common error responses

Run them with:

```bash
python -m unittest discover -s tests
```

## Notes on validation and behavior

- the API refuses to start sessions until enough questions are seeded to support the configured session size
- answers are compared directly with the stored `correct_answer`
- the same question cannot be answered twice in one session
- if MongoDB is unavailable at startup, the app still starts and `/health` returns a degraded `503` response instead of crashing silently
- if the question bank runs out before the configured limit, the session is completed cleanly with `completion_reason` set to `question_bank_exhausted`
- session writes use a simple version field so concurrent updates surface as clean `409` conflicts instead of silent overwrites
- `/results` is available only after the session is complete

## Demo flow

If you only have two minutes, show this sequence:

1. `POST /sessions`
2. `GET /sessions/{session_id}/next-question`
3. submit one correct answer and explain why the next question got harder
4. submit one incorrect answer and explain why the ability adjusts downward
5. show `GET /sessions/{session_id}/results` and point out final ability, weak topics, weak tags, and the study plan behavior

## AI Log

I used AI tooling to speed up scaffolding, pressure-test the adaptive update formula, draft and tighten the question bank, expand edge-case handling, and improve the README. The core logic, API behavior, MongoDB schema, fallback behavior, and final review against the assignment rubric were still checked manually. The main thing AI could not verify on its own was a live end-to-end run against a real local MongoDB instance and a real OpenAI key, since those depend on the local machine and credentials.
