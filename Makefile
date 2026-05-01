.PHONY: up down logs migrate smoke test lint fmt

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=200

migrate:
	docker compose exec api poetry run alembic upgrade head

smoke:
	poetry run python scripts/smoke_requests.py --env-file scripts/.env

test:
	poetry run pytest -q

lint:
	poetry run ruff check .
	poetry run mypy src

fmt:
	poetry run ruff format .
