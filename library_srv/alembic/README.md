# Alembic Migrations

## Установка зависимостей

После добавления `alembic` в `pyproject.toml`, установите зависимости:

```bash
cd library_srv
uv sync  # или pip install -e .
```

## Использование миграций

### Применить все миграции

```bash
cd library_srv
alembic upgrade head
```

### Создать новую миграцию (автогенерация)

```bash
cd library_srv
alembic revision --autogenerate -m "описание изменений"
```

### Откатить последнюю миграцию

```bash
cd library_srv
alembic downgrade -1
```

### Просмотреть текущую версию БД

```bash
cd library_srv
alembic current
```

### Просмотреть историю миграций

```bash
cd library_srv
alembic history
```

## Текущие миграции

- `001_add_event_context` - Добавляет поле `event_context` (TEXT, nullable) в таблицу `character_events`

## Примечания

- Миграции используют синхронное подключение к БД через `DATABASE_URL_SYNC`
- Все модели должны быть импортированы в `alembic/env.py` для автогенерации
- В продакшене рекомендуется применять миграции через CI/CD или отдельный процесс, а не через `create_all` в `main.py`
