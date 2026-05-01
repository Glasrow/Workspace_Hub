# Smoke Checklist (Manual)

No pytest here; run quick curl checks against a live local stack.

Prereqs: set `$TOKEN`, `$WS`, optional `$WS2` (another workspace id from another membership/account), and base URL `http://localhost:8000/api/v1`.
Headers: `-H "Authorization: Bearer $TOKEN" -H "X-Workspace-Id: $WS" -H "Content-Type: application/json"`.

Happy path:
1. Create tags: `POST /tags` with `{"name":"work"}` and `{"name":"urgent"}`.
2. Create project: `POST /projects` with `{"name":"Inbox"}`.
3. Create task: `POST /tasks` with `{"title":"T1","priority":3,"tags":["work","urgent"]}`.
4. Patch tags replace-set: `PATCH /tasks/{task_id}` with `{"tags":["work"]}`.
5. Repeat the same patch once; expect `200` and unchanged tags (idempotent).
6. List with filters combined: `GET /tasks?status=todo&project_id={project_id}&due_from=...&due_to=...&tag=work&limit=20&offset=0`.

Negative cases:
1. Missing `X-Workspace-Id`: call `GET /tasks` without workspace header -> expect `400/401` (depends on current auth/workspace dependency behavior).
2. Patch invalid status: `PATCH /tasks/{task_id}` with `{"status":"bad"}` -> `422`.
3. Patch null non-nullable: `PATCH /tasks/{task_id}` with `{"status":null}` or `{"priority":null}` -> `422`.
4. Cross-workspace patch (optional if `$WS2` exists): use `$WS2` and patch `{task_id}` from `$WS` -> `404` (`task not found`).
5. Cross-workspace read (optional if `$WS2` exists): use `$WS2`, list tasks, verify `{task_id}` from `$WS` is not visible.
6. Invalid date format: `GET /tasks?due_from=not-a-date` -> FastAPI commonly returns `422` on query parse errors.

Hint: get workspace ids via `GET /auth/workspaces`.
Hint: copy `task_id` and `project_id` from create responses for later steps.
