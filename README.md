English version: [README.en.md](./README.md)

# Productivity Hub

Backend-проект уровня портфолио: modular monolith для продуктивности (задачи, заметки, планер, фоновые события).

## Что это

Productivity Hub — модульный монолитный backend с API и фоновой обработкой событий.

## Iteration 1: уже готово

- Домены: IAM / Tags / Projects / Tasks / Notes / Planner.
- Event pipeline: transactional outbox + publisher + idempotent consumer.
- Smoke-сценарий для быстрой проверки ключевых API-потоков.
- Интеграционные тесты на `pytest`.

## Iteration 2: план

- Coach: Pomodoro / Habits / Reminders.
- Надежность очередей: retry и dead-letter обработка.
- Метрики и наблюдаемость.
- Расширение тестового покрытия.

## Стек

- FastAPI
- SQLAlchemy async
- Alembic
- Postgres
- Redis
- RabbitMQ
- Celery / Celery Beat
- Docker Compose
- Pytest

## Контракт ошибок API

Все error-ответы возвращаются в едином формате:

- `code` — machine-readable код ошибки
- `message` — человекочитаемое описание
- `details` — optional, дополнительные детали (например, ошибки валидации)

Пример:

```json
{
  "code": "validation_error",
  "message": "Request validation error",
  "details": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address"
    }
  ]
}
```

Типичные ошибки:

- `422 validation_error` — невалидный входной payload.
- `401 http_401` — например, `missing refresh cookie`.
- `404 task_not_found` — доменная ошибка: задача не найдена.

### X-Request-ID

- Сервер принимает входящий `X-Request-ID` из запроса или генерирует новый UUID.
- Сервер возвращает `X-Request-ID` в ответе.
- Это позволяет удобно связывать запросы и логи при трассировке.

## Быстрый старт

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec api poetry run alembic upgrade head
docker compose exec api poetry run pytest -q
```

## Smoke

Пример команды, проверь актуальный путь:

```bash
python scripts/smoke_requests.py --env-file scripts/.env
```

Альтернатива через Makefile:

```bash
make smoke
```

## Архитектура

- Modular monolith: один deployable backend с четкими границами модулей.
- Outbox pattern: публикация событий из транзакционно зафиксированной таблицы `outbox`.
- Idempotent consumer: дедупликация обработанных событий для at-least-once доставки.

## Важно

Не коммитим:

- `.env`
- `.venv`
- `__pycache__`
- `.pytest_cache`
- `.ruff_cache`
- `celerybeat-schedule`
