from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger

from config import settings
from database import init_db
from logging_config import setup_logging
from routers import analytics, sales


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info("Starting {} v{}", settings.app_title, settings.app_version)
    init_db()
    logger.info("Database ready: {}", settings.database_url)
    logger.info("Swagger API docs: http://0.0.0.0:8000/docs")
    logger.info("ReDoc API docs: http://0.0.0.0:8000/redoc")
    yield
    logger.info("Shutting down")


app = FastAPI(
    title=settings.app_title,
    description=settings.app_description,
    version=settings.app_version,
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "Health",
            "description": "Проверка работоспособности сервиса",
        },
        {
            "name": "Sales",
            "description": (
                "CRUD-операции с продажами: добавление (batch), получение с фильтрацией и пагинацией"
            ),
        },
        {
            "name": "Analytics",
            "description": (
                "Аналитические эндпоинты: агрегированные метрики, конвертация в USD, топ продуктов, загрузка CSV"
            ),
        },
    ],
)

app.include_router(sales.router)
app.include_router(analytics.router)


_HEALTH_RESPONSE = {
    200: {
        "content": {
            "application/json": {
                "example": {
                    "status": "ok",
                    "service": "sales-aggregator",
                    "version": "1.0.0",
                }
            }
        }
    }
}


def _health_payload() -> dict:
    return {
        "status": "ok",
        "service": "sales-aggregator",
        "version": settings.app_version,
    }


@app.get(
    "/",
    tags=["Health"],
    summary="Health check",
    description=(
        "Возвращает статус сервиса. Используется для проверки доступности. "
        "Доступны также алиасы `/health` и `/healthz`"
    ),
    responses=_HEALTH_RESPONSE,
)
def root():
    return _health_payload()


@app.get(
    "/health",
    tags=["Health"],
    summary="Health check (alias)",
    description="Алиас `/` - привычный путь для Docker Compose / Kubernetes / load balancers",
    responses=_HEALTH_RESPONSE,
)
def health():
    return _health_payload()


@app.get(
    "/healthz",
    tags=["Health"],
    summary="Health check (k8s alias)",
    description="Алиас `/` в стиле Kubernetes healthz",
    responses=_HEALTH_RESPONSE,
)
def healthz():
    return _health_payload()
