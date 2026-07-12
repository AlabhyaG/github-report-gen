# GitHub Profile Report Generator

An async, fault-tolerant report generation service built with **FastAPI + Celery + Redis**, demonstrating production task-orchestration patterns beyond basic "fire a background job" usage.

Given a GitHub username, the service fans out into independent parallel tasks that each pull a different slice of that user's public data, write their results idempotently, and recover gracefully from transient failures — without blocking the request thread or relying on Celery's default (and fragile) group/chord completion model.

## What it does

`POST /reports` with a GitHub username kicks off 4 parallel Celery tasks:

| Section | Data |
|---|---|
| **Profile** | Name, bio, followers, following, public repo count |
| **Repos** | Top repos by stars, total stars, languages used |
| **Activity** | Recent public event breakdown (pushes, PRs, etc.) |
| **Contributor Stats** | Per-repo contributor counts — deliberately the most failure-prone task, since it makes multiple sequential GitHub API calls and can hit rate limits |

Each task writes its own section to the database independently and idempotently. `GET /reports/{id}` returns live progress; `GET /reports/{id}/full` returns the complete assembled report.

## Architecture & design decisions

This project is intentionally built to *demonstrate judgment*, not just "call `.delay()` and move on." A few decisions worth highlighting:

**Independent writes over Celery chords.** A natural first instinct for "run 4 tasks in parallel, then assemble one result" is Celery's `chord` primitive. Chords fail *closed* by default, though — if even one task in the group fails permanently, the callback silently never fires, and the entire report is lost even if 3 of 4 sections succeeded. This project instead has each task independently upsert its own section as it finishes, trading away chord's automatic "all done" signal for fault isolation and partial-result visibility — a user still gets 3 working sections even if GitHub rate-limits the 4th.

**Idempotent upserts.** Every section write is keyed on a unique `(report_id, section_name)` constraint. Re-running any task — whether from a retry, a duplicate delivery, or a manual re-trigger — always converges to the same end state instead of creating duplicate rows. This matters because Celery + Redis only guarantees *at-least-once* delivery, not exactly-once; idempotency is what makes that safe.

**Selective retries with exponential backoff.** The contributor-stats task distinguishes GitHub's rate-limit response (403 + `X-RateLimit-Remaining: 0`) from other failures. Rate limits are retried with exponential backoff (`2^retries` seconds); everything else fails immediately, since retrying a permanent failure (like a malformed request) just burns worker capacity for zero chance of success.

**Dead-letter queue.** Once a task exhausts its retries, it's written to a dedicated `dlq` table rather than silently disappearing — a minimal but real example of not losing failed work.

**Celery Beat for monitoring.** A periodic task sweeps the DLQ and surfaces stuck work. It currently logs/alerts rather than auto-retrying — a deliberate choice, since naive auto-retry without a bounded retry-count risks infinite retry loops on permanently-broken entries.

## Stack

- **FastAPI** — API layer, built with an application factory pattern for clean router separation
- **Celery** — async task orchestration
- **Redis** — broker (task queue) and result backend, on separate logical DBs
- **SQLAlchemy + SQLite** — persistence
- **Celery Beat** — periodic DLQ monitoring
- **Flower** — real-time task monitoring dashboard

## Running it

Five processes, run concurrently (each in its own terminal, venv activated):

```bash
# 1. Redis
redis-server

# 2. Celery worker
celery -A tasks worker --loglevel=info --pool=solo   # --pool=solo needed on Windows

# 3. Celery Beat (periodic DLQ sweep)
celery -A tasks beat --loglevel=info

# 4. Flower (monitoring dashboard)
celery -A tasks flower

# 5. FastAPI app
uvicorn main:app --reload
```

Then:
- API docs: `http://127.0.0.1:8000/docs`
- Flower dashboard: `http://localhost:5555`

## Project structure

```
github_report_gen/
├── main.py                  # entry point — calls create_app()
├── celery_app.py             # Celery instance + Beat schedule config
├── tasks.py                  # the 4 section tasks + DLQ sweeper
├── app/
│   ├── factory.py             # FastAPI app factory
│   └── routers/
│       └── reports.py         # report endpoints
└── models/
    ├── db.py                  # SQLAlchemy engine/session setup
    └── tables.py               # Report, ReportSection, DLQ schemas
```

## Possible extensions

- Bounded auto-retry from the DLQ sweeper (currently alert-only, to avoid infinite retry loops on permanently-broken entries)
- Redis Streams instead of Lists for the broker, for replay/consumer-group semantics
- Queue-based routing to separate CPU-bound vs I/O-bound worker pools
