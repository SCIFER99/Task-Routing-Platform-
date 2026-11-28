# SPEC-1 — Terac Task Routing

## Background
Coordinate expertise-based offers with operator control over unreliable asynchronous routing.

## Requirements
- Must: create and submit tasks, match expertise, show task age and status, override pending or offered assignments, recover declines/failures, persist history and enforce one active assignee.
- Must: honor 5–20 second response time and 20% unresolved probability in normal mode.
- Should: expose overdue warning without asserting failure, support deterministic demos, persist through restart.
- Could: add authentication and independent contributor portal.
- Won't: implement research execution after acceptance or advanced recommendation algorithms.

## Method
FastAPI serves Jinja2 HTML; HTMX polls the queue every two seconds. A lifespan worker checks durable scheduled jobs every half second in a thread. SQLite is the only durable dependency. Direct sqlite3 replaces the initially proposed ORM to keep transaction boundaries explicit.

Tables: contributors(id,name); expertise(contributor,area); tasks(id,title,area,priority,created,state,generation); jobs(id,task,generation,started,due,candidate,returned); assignments(id,task,contributor,state,source,created); events(id,task,at,actor,message); metadata(key). Exact DDL in store.py. A partial unique index enforces one offered or accepted assignment per task.

All mutations use BEGIN IMMEDIATE transactions. Generation tokens invalidate older jobs and stale operator forms. An engine response applies only if the task is routing and its generation matches. Late responses are recorded once but never overwrite a newer decision. A manual action against stale state receives HTTP 409; refresh and retry. Accepted is terminal. Assignment responses target the exact offer ID. Declined or failed offers remain in records and audit history; retry can select the same person because no exclusion policy was specified.

The simulator persists candidate and due timestamp at submission, with null due for unresolved jobs. These private fields are not shown to operators. Restart processes overdue responses, not a fresh random draw. No automatic timeout or retry. Delayed is derived from current request age >20 seconds.

```plantuml
@startuml
[*] --> Routing
Routing --> Offered : match or manual assignment
Routing --> NoMatch : no match
Routing --> Routing : operator retry
NoMatch --> Routing : retry
NoMatch --> Offered : manual
Offered --> Offered : replace offer
Offered --> Accepted
Offered --> Declined
Offered --> Failed
Declined --> Routing : retry
Failed --> Routing : retry
Declined --> Offered : manual
Failed --> Offered : manual
Accepted --> [*]
@enduml
```

## Implementation
store.py implements data schema and transactional services; main.py handles routes, worker and HTML views; templates contain dashboard and forms. Docker Compose mounts a persistent volume. Tests use an injectable clock.

## Milestones
1. Persistence and seed data.
2. Routing simulator and generation guards.
3. Operator UI and recovery.
4. Automated test suite and packaging.

## Gathering Results
Verify routine routing, indefinite pending, manual override with late response, recovery, competing writes, multiple jobs and restart. Track future production response latency, stale response count, intervention rate and time to acceptance. Current evaluation is automated tests; browser usability and deployment smoke tests remain outstanding.

## Need Professional Help in Developing Your Architecture?
Please contact me at [sammuti.com](https://sammuti.com) :)
