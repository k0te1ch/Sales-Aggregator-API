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


@app.get(
    "/",
    tags=["Health"],
    summary="Health check",
    description="Возвращает статус сервиса. Используется для проверки доступности",
    responses={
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
    },
)
def root():
    return {
        "status": "ok",
        "service": "sales-aggregator",
        "version": settings.app_version,
    }
