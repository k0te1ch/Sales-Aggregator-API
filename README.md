# Sales Aggregator API (тестовое задание)

REST API для загрузки, хранения и агрегации данных о продажах с маркетплейсов (Ozon, Wildberries, Yandex Market)

## Стек технологий

| Компонент       | Технология                  |
| --------------- | --------------------------- |
| Фреймворк       | FastAPI                     |
| ORM / БД        | SQLAlchemy 2.0 + SQLite     |
| Валидация       | Pydantic v2                 |
| Конфигурация    | pydantic-settings (`.env`)  |
| Работа с CSV    | Pandas                      |
| HTTP-клиент     | httpx (async)               |
| Логирование     | loguru (stdout + JSON-файл) |
| Тесты           | pytest                      |
| Контейнеризация | Docker + Docker Compose     |

## Быстрый старт

```bash
git clone https://github.com/k0te1ch/Sales-Aggregator-API.git sales-aggregator
cd sales-aggregator
```

### Установка зависимостей

#### Через poetry (основной способ)

```bash
poetry install
```

> Docker-образ также собирается через poetry, без pip (почти =) )

#### Через pip (альтернативный)

```bash
pip install -r requirements.txt
```

#### Запуск

```bash
uvicorn main:app --reload
```

### Docker Compose

```bash
docker compose up --build
```

Приложение будет доступно на <http://localhost:8000>

Swagger UI: <http://127.0.0.1:8000/docs>

Данные SQLite и логи сохраняются в Docker Volumes (`sales-data`, `sales-logs`)

## Конфигурация

Настройки загружаются из переменных окружения или `.env`-файла. Пример - `.env.example`

| Переменная           | По умолчанию                                 | Описание                               |
| -------------------- | -------------------------------------------- | -------------------------------------- |
| `DATABASE_URL`       | `sqlite:///./sales.db`                       | Строка подключения SQLAlchemy          |
| `CBR_API_URL`        | `https://www.cbr-xml-daily.ru/daily_json.js` | URL API курсов ЦБ РФ                   |
| `CURRENCY_CACHE_TTL` | `3600`                                       | TTL кэша курса валют (в секундах)      |
| `LOG_LEVEL`          | `INFO`                                       | Уровень логирования                    |
| `LOG_JSON`           | `true`                                       | Писать JSON-логи в файл `logs/app.log` |
| `PAGE_SIZE_DEFAULT`  | `20`                                         | Размер страницы по умолчанию           |
| `PAGE_SIZE_MAX`      | `100`                                        | Максимальный размер страницы           |

## API эндпоинты

| Метод | Путь                         | Описание                                 |
| ----- | -------------------------    | ---------------------------------------- |
| GET   | `/` / `/health` / `/healthz` | Health check (три алиаса)                |
| POST  | `/sales`                     | Добавить продажи (batch)                 |
| GET   | `/sales`                     | Список продаж с фильтрацией и пагинацией |
| GET   | `/analytics/summary`         | Агрегированные метрики за период         |
| GET   | `/analytics/summary-usd`     | Метрики в USD по курсу ЦБ РФ             |
| GET   | `/analytics/top-products`    | Топ продуктов за период                  |
| POST  | `/analytics/upload-csv`      | Загрузка продаж из CSV-файла             |

### POST /sales

Возвращает **201 Created** при успехе. Принимает JSON-массив объектов продаж. Каждый объект валидируется:

- `order_id` - уникальный идентификатор заказа (дубликаты пропускаются)
- `marketplace` - только `ozon`, `wildberries`, `yandex_market`
- `price`, `cost_price` - строго > 0
- `quantity` - >= 1
- `sold_at` - дата не из будущего

> [!Note]
> Это не указано в тестовом задании, но подразумевается:
>
> **Уникальность `order_id`:** дубликаты (как внутри батча, так и по отношению к существующим записям) автоматически пропускаются. Ответ содержит поле `duplicates` со списком пропущенных `order_id`

### GET /sales

Query-параметры (все опциональные): `marketplace`, `status`, `date_from`, `date_to`, `page`, `page_size`

### GET /analytics/summary

Обязательные: `date_from`, `date_to`. Опциональные: `marketplace`, `group_by` (`marketplace` | `date` | `status`)

Возвращаемые метрики:

- `total_revenue` - выручка (delivered)
- `total_cost` - себестоимость (delivered)
- `gross_profit` - revenue - cost
- `margin_percent` - (profit / revenue) \* 100
- `total_orders` - количество уникальных order_id
- `avg_order_value` - средний чек
- `return_rate` - доля возвратов (%)

### GET /analytics/summary-usd

Аналогичен `/analytics/summary`, но все денежные метрики конвертированы в USD

Курс запрашивается из API ЦБ РФ. Если API недоступен - возвращается **503**

> **Почему `async def`?** Этот эндпоинт объявлен как `async def`, потому что
> внутри выполняется `await get_usd_rate()` - асинхронный HTTP-запрос к ЦБ РФ
> через `httpx.AsyncClient`. Это позволяет не блокировать event loop FastAPI
> во время ожидания ответа от внешнего API

### GET /analytics/top-products

Обязательные: `date_from`, `date_to`. Опциональные: `sort_by` (`revenue` | `quantity` | `profit`), `limit`

### POST /analytics/upload-csv

Принимает CSV-файл (`multipart/form-data`). Ожидаемые колонки: `order_id`, `marketplace`, `product_name`, `quantity`, `price`, `cost_price`, `status`, `sold_at`

Вся бизнес-логика (парсинг Pandas, построчная валидация, batch-вставка, сбор отчёта) вынесена в сервис `services/csv_import.py` - роутер остаётся тонкой обёрткой над HTTP. Строки с дублирующимися `order_id` (уже существующими в БД) учитываются в `errors` с пояснением

## Архитектурные решения

### Currency-сервис и asyncio.Lock

Сервис курсов валют (`services/currency.py`) реализован как **async-функция** с TTL-кэшем в памяти

Ключевая особенность - использование `asyncio.Lock`:

```python
async with _lock:
    # check cache → fetch if stale → update cache
```

Это предотвращает **thundering herd** проблему: если 100 запросов к `/analytics/summary-usd`
приходят одновременно при протухшем кэше, только **первый** корутин обратится к API ЦБ РФ,
а остальные 99 дождутся и возьмут уже закэшированный результат. Без `asyncio.Lock` все 100
запросов ушли бы в сеть одновременно, что привело бы к:

- Лишней нагрузке на внешний API
- Race condition при обновлении `_cache`
- Возможным таймаутам при большом числе параллельных запросов

### SQLAlchemy

Вместо raw SQL используется SQLAlchemy 2.0 ORM:

- Декларативная модель `SaleRow` с индексами на `marketplace`, `status`, `sold_at`
- `order_id` имеет `unique=True` constraint на уровне БД - дубликаты невозможны даже при обходе API
- При batch-вставке дубликаты определяются заранее (SELECT + проверка внутри батча) и пропускаются без ошибки
- Пагинация `GET /sales` реализована на стороне БД через `get_paginated_sales()` (`LIMIT/OFFSET` + отдельный `SELECT COUNT(*)`) - не тянет все строки в память
- Dependency injection через `Depends(get_db)` - легко подменяется в тестах

### Логирование

Два sink через loguru:

1. **stdout** - цветной human-readable формат для разработки
2. **JSON-файл** (`logs/app.log`) - структурированные логи для продакшена, с ротацией 10 MB, хранение 7 дней

## Структура проекта

```text
sales_aggregator/
├── main.py               # FastAPI app, lifespan, OpenAPI tags
├── config.py             # pydantic-settings (Загрузка .env)
├── database.py           # SQLAlchemy engine, ORM model, session
├── logging_config.py     # loguru setup
├── models/
│   ├── sale.py           # Pydantic-модели продаж
│   └── analytics.py      # Модели ответов аналитики
├── routers/
│   ├── sales.py          # POST/GET /sales
│   └── analytics.py      # /analytics/* endpoints
├── services/
│   ├── storage.py        # CRUD операции (SQLAlchemy)
│   ├── aggregation.py    # Агрегация через Pandas
│   ├── csv_import.py     # Импорт продаж из CSV (Pandas + валидация)
│   └── currency.py       # Async currency с asyncio.Lock
├── tests/
│   ├── conftest.py       # Fixtures
│   ├── test_models.py    # Валидация Pydantic
│   ├── test_sales.py     # POST/GET /sales
│   ├── test_analytics.py # Summary, top-products
│   ├── test_currency.py  # USD conversion, 503
│   ├── test_csv.py       # CSV upload
│   └── test_uniqueness.py # order_id uniqueness
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

## Тесты

### Запуск напрямую через pytest

```bash
pytest tests/ -v
```

### Запуск через poetry

```bash
poetry run pytest tests/ -v
```

Тесты используют `dependency_overrides` FastAPI - не требуют внешних сервисов

Мок для currency API - `unittest.mock.AsyncMock` патчит `get_usd_rate`, чтобы тесты не зависели от доступности ЦБ РФ. Отдельно есть тесты на полную цепочку через мок `httpx.AsyncClient` - проверяется, что при `ConnectError` / `HTTPStatusError` эндпоинт `/analytics/summary-usd` отдаёт **503**

## Линтер

В проекте настроен **ruff** (конфиг в `pyproject.toml`):

```bash
poetry run ruff check .       # проверка
poetry run ruff format .      # автоформатирование
```

Включены правила: `E`, `W`, `F`, `I` (isort), `B` (bugbear), `UP` (pyupgrade), `SIM` (simplify)
