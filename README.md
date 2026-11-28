# Terac — Routing desk

A Python full-stack technical assessment. FastAPI, Jinja2, HTMX, SQLite.

## Run
Requires Python 3.12+.
```sh
python -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
pip install -r requirements-dev.txt
uvicorn main:app --reload
```
Open http://localhost:8000. Alternatively run `docker compose up --build`.
Docker binds to localhost and preserves SQLite in a named volume. `docker compose down -v` deletes all data.
HTMX is loaded from a pinned CDN URL; without internet, normal navigation, forms and manual refresh still work, but live polling does not.

## Demonstration
1. Create a Finance task with Return normally. Wait 5–20 seconds, refresh the detail page, and accept the offer.
2. Create a high-priority task with Never return. After 20 seconds the queue warns that it is taking longer than expected, without declaring failure.
3. Create a task with Return normally and manually assign immediately. After 20 seconds refresh detail; history records that the late response was ignored.
4. Decline or fail an offered assignment with a reason. Restart routing or manually select an eligible contributor.
5. Start several tasks and restart the server while pending; due jobs are processed on startup, unresolved jobs stay pending.
The default normal scenario independently draws a 20% chance of no response and otherwise a uniform 5–20 second delay. Demo modes intentionally bypass that probability. Seed tasks are inserted once.

## Tests
`python -m pytest -q` — deterministic fake-clock service tests and HTTP smoke test.
10 tests passed in the authoring environment (Python 3.13). Docker build and real-browser behavior were not verified.

## Architecture
See SPEC.md. No external matching service, authentication, contributor portal or production security controls. This is a local demonstration. Do not expose publicly.
