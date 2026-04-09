from datetime import date

from fastapi import APIRouter, Depends, Query
from loguru import logger
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models.sale import (
    Marketplace,
    PaginatedSales,
    SaleCreate,
    SaleResponse,
    SalesBatchResult,
    Status,
)
from services.storage import add_sales, get_paginated_sales

router = APIRouter(tags=["Sales"])


@router.post(
    "/sales",
    response_model=SalesBatchResult,
    status_code=201,
    summary="Добавить продажи (batch)",
    description=(
        "Принимает **список** объектов продаж и сохраняет их в базу данных\n\n"
        "Каждый объект проходит Pydantic-валидацию:\n"
        "- `marketplace` - только `ozon` / `wildberries` / `yandex_market`\n"
        "- `price`, `cost_price` > 0\n"
        "- `quantity` >= 1\n"
        "- `sold_at` - корректная дата, не из будущего\n\n"
        "При ошибке валидации возвращается **422** с подробным описанием"
    ),
    responses={
        201: {
            "description": "Продажи успешно добавлены",
            "content": {"application/json": {"example": {"added": 3}}},
        },
        422: {"description": "Ошибка валидации входных данных"},
    },
)
def create_sales(sales: list[SaleCreate], db: Session = Depends(get_db)):
    logger.info("POST /sales - batch of {} item(s)", len(sales))
    result = add_sales(db, sales)
    return SalesBatchResult(added=result.added, duplicates=result.duplicates)


@router.get(
    "/sales",
    response_model=PaginatedSales,
    summary="Список продаж с фильтрацией и пагинацией",
    description=(
        "Возвращает постраничный список продаж\n\n"
        "Все query-параметры **опциональны** - без фильтров вернутся все записи\n\n"
        "Пагинация: `page` (от 1) и `page_size` (1–100, по умолчанию 20)"
    ),
    responses={
        200: {"description": "Постраничный список продаж"},
    },
)
def list_sales(
    marketplace: Marketplace | None = Query(None, description="Фильтр по маркетплейсу"),
    status: Status | None = Query(None, description="Фильтр по статусу заказа"),
    date_from: date | None = Query(None, description="Начало периода (YYYY-MM-DD)"),
    date_to: date | None = Query(None, description="Конец периода (YYYY-MM-DD)"),
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        settings.page_size_default,
        ge=1,
        le=settings.page_size_max,
        description="Размер страницы",
    ),
    db: Session = Depends(get_db),
):
    items, total = get_paginated_sales(
        db,
        marketplace=marketplace.value if marketplace else None,
        status=status.value if status else None,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )

    pages = max(1, -(-total // page_size))

    logger.info("GET /sales - total={}, page={}/{}", total, page, pages)

    return PaginatedSales(
        items=[SaleResponse.model_validate(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )
