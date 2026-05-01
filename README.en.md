# Productivity Hub

Portfolio-grade modular monolith backend for productivity workflows across tasks, notes, planner entries, and event-driven background processing.

## Elevator Pitch

- Modular monolith with clear boundaries, fast iteration speed, and low ops overhead.
- Async-first FastAPI + SQLAlchemy stack suitable for production-style backend development.
- Workspace-scoped multi-tenant API with authenticated access and role-based memberships.
- Task/Note/Planner domains designed for practical product behavior, not demo-only CRUD.
- Reliable event flow with transactional outbox publishing and idempotent consumer handling.
- Dockerized local environment for reproducible onboarding and smoke testing.

## Architecture

### Why modular monolith

This project intentionally uses a modular monolith to balance product velocity and engineering quality:

- One deployable backend keeps development and operations simple.
- Internal module boundaries make the codebase maintainable as features grow.
- Strong transactional consistency is easy where it matters.
- Event boundaries (`outbox` + consumer dedupe) keep a future move to services viable.

### Modules

- `ph/iam`  
  Authentication, token lifecycle, membership-aware workspace access dependencies.
- `ph/domain`  
  Core product domains: tags, projects, tasks, notes, planner.
- `ph/worker`  
  Celery app, periodic jobs, outbox publishing, event consumption.
- `ph/core`  
  Shared infrastructure: config, DB setup, base models, common utilities.
- `alembic`  
  Database migration history and schema evolution.

## Tech Stack

- Python 3.12
- FastAPI
- SQLAlchemy 2.0 (async)
- Alembic
- PostgreSQL
- Celery
- RabbitMQ
- Redis
- Docker Compose

## Quickstart

### 1) Create `.env` from `.env.example`

Bash:

```bash
cp .env.example .env
```

PowerShell:

```powershell
Copy-Item .env.example .env
```

### 2) Start the stack

```bash
docker compose up -d --build
```

### 3) Run migrations

```bash
docker compose exec api poetry run alembic upgrade head
```

## Auth Demo

Register:

```bash
curl -X POST "http://localhost:8000/api/v1/auth/register" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "demo",
    "email": "demo@example.com",
    "password": "StrongPass123!",
    "workspace_name": "Demo Workspace"
  }'
```

Login:

```bash
curl -X POST "http://localhost:8000/api/v1/auth/login" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "demo@example.com",
    "password": "StrongPass123!"
  }'
```

`StrongPass123!` is for local demo only. Use a different strong password in any non-demo environment.

Use the returned access token in every protected request:

```text
Authorization: Bearer <access_token>
```

## Workspace Header

Most domain endpoints are workspace-scoped and require `X-Workspace-Id`.

### How to get `workspace_id`

```bash
curl "http://localhost:8000/api/v1/auth/workspaces" \
  -H "Authorization: Bearer <access_token>"
```

Response shape:

```json
[
  {
    "workspace": {
      "id": "uuid",
      "name": "Demo Workspace"
    },
    "role": "owner"
  }
]
```

Take workspace id from `item["workspace"]["id"]`.

### How to pass `X-Workspace-Id`

```bash
curl "http://localhost:8000/api/v1/tasks" \
  -H "Authorization: Bearer <access_token>" \
  -H "X-Workspace-Id: <workspace_id>"
```

## Demo Scenario (20 HTTP Requests)

Use this as a realistic API walkthrough after startup.

1. `GET /api/v1/health`
2. `GET /api/v1/ready`
3. `POST /api/v1/auth/register`
4. `POST /api/v1/auth/login`
5. `GET /api/v1/auth/me`
6. `GET /api/v1/auth/workspaces`
7. `POST /api/v1/tags` (`work`)
8. `POST /api/v1/tags` (`urgent`)
9. `GET /api/v1/tags`
10. `POST /api/v1/projects` (`Inbox`)
11. `GET /api/v1/projects`
12. `POST /api/v1/tasks` (task with tags)
13. `GET /api/v1/tasks?status=todo&limit=20&offset=0`
14. `GET /api/v1/tasks?tag=work&limit=20&offset=0`
15. `PATCH /api/v1/tasks/{task_id}` (partial update + tags replace-set)
16. `POST /api/v1/notes`
17. `GET /api/v1/notes?q=outbox&limit=20&offset=0`
18. `PATCH /api/v1/notes/{note_id}`
19. `POST /api/v1/planner` (`kind=event`)
20. `GET /api/v1/planner?day=YYYY-MM-DD&limit=50&offset=0`

## Smoke Script

### Prepare `scripts/.env`

Bash:

```bash
cp scripts/.env.example scripts/.env
```

PowerShell:

```powershell
Copy-Item scripts/.env.example scripts/.env
```

### Run

```bash
python scripts/smoke_requests.py --env-file scripts/.env
```

```bash
make smoke
```

## Events: Outbox + Idempotent Consumer

Event pipeline:

`outbox row -> beat -> publish_outbox_batch -> exchange ph.events -> consumer -> processed_events`

Delivery guarantees:

- At-least-once delivery.
- Idempotent consumer behavior via dedupe in `processed_events`.

## Outbox Smoke Check

Watch background services:

```bash
docker compose logs -f beat worker
```

Portable SQL check:

```bash
docker compose exec -T postgres sh -lc 'psql -U "$POSTGRES_USER" -d "${POSTGRES_DB:-$POSTGRES_USER}" -c "select event_id,type,published_at,attempts,last_error from outbox order by created_at desc limit 20;"'
```

## Troubleshooting

### Missing `X-Workspace-Id`

- Protected domain endpoints require workspace scope.
- Fetch valid workspace membership using `GET /api/v1/auth/workspaces`.
- Pass `X-Workspace-Id` for a workspace where the current user is a member.

### `alembic upgrade head` fails

- Ensure the API and Postgres containers are running: `docker compose ps`.
- Verify DB-related values in `.env`.
- Re-run inside container: `docker compose exec api poetry run alembic upgrade head`.

### Port conflicts

- Common ports: API `8000`, Postgres `5432`, RabbitMQ `5672`/`15672`, Redis `6379`.
- Stop local conflicting processes or remap compose ports.

### Worker/beat not publishing

- Check service states with `docker compose ps`.
- Validate broker/cache env settings.
- Inspect logs: `docker compose logs -f beat worker rabbitmq`.

## Developer Commands

Existing Make targets:

```bash
make up
make migrate
make logs
make smoke
make down
```
