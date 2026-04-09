from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from loguru import logger
from sqlalchemy.orm import Session

from database import get_db
from models.analytics import (
    CsvUploadResult,
    GroupBy,
    GroupedSummary,
    SortBy,
    SummaryMetrics,
    SummaryResponse,
    TopProductsResponse,
)
from models.sale import Marketplace
from services.aggregation import get_summary, get_top_products
from services.csv_import import CsvParseError, import_sales_from_csv
from services.currency import get_usd_rate

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/summary",
    response_model=SummaryResponse,
    summary="Агрегированные метрики за период",
    description=(
        "Рассчитывает ключевые метрики продаж за указанный период:\n\n"
        "| Метрика | Формула |\n"
        "| --- | --- |\n"
        "| `total_revenue` | sum(price * quantity) для delivered |\n"
        "| `total_cost` | sum(cost_price * quantity) для delivered |\n"
        "| `gross_profit` | revenue - cost |\n"
        "| `margin_percent` | (profit / revenue) * 100 |\n"
        "| `total_orders` | count(unique order_id) |\n"
        "| `avg_order_value` | revenue / total_orders |\n"
        "| `return_rate` | returned / (delivered + returned) * 100 |\n\n"
        "Опциональная группировка: `marketplace`, `date`, `status`"
    ),
    responses={200: {"description": "Метрики успешно рассчитаны"}},
)
def summary(
    date_from: date = Query(
        ..., description="Начало периода (YYYY-MM-DD)", examples=["2025-03-01"]
    ),
    date_to: date = Query(..., description="Конец периода (YYYY-MM-DD)", examples=["2025-03-31"]),
    marketplace: Marketplace | None = Query(
        None, description="Фильтр по маркетплейсу", examples=["ozon"]
    ),
    group_by: GroupBy | None = Query(
        None,
        description="Группировка: `marketplace` | `date` | `status`",
        examples=["marketplace"],
    ),
    db: Session = Depends(get_db),
):
    logger.info(
        "GET /analytics/summary - {}-{}, mp={}, group={}",
        date_from,
        date_to,
        marketplace,
        group_by,
    )
    result = get_summary(
        db,
        date_from,
        date_to,
        marketplace.value if marketplace else None,
        group_by.value if group_by else None,
    )
    return SummaryResponse(**result)


# Этот эндпоинт объявлен как async def, потому что внутри используется
# await get_usd_rate() - асинхронный вызов httpx к API ЦБ РФ
# Кэш курса защищён asyncio.Lock, что исключает race condition
# при одновременных запросах к этому эндпоинту при протухшем кэше


@router.get(
    "/summary-usd",
    response_model=SummaryResponse,
    summary="Метрики в USD по курсу ЦБ РФ",
    description=(
        "Аналогичен `/analytics/summary`, но все денежные метрики "
        "конвертированы в **USD** по текущему курсу ЦБ РФ.\n\n"
        "- Курс запрашивается из `https://www.cbr-xml-daily.ru/daily_json.js`\n"
        "- Кэшируется на 1 час (настраивается через `CURRENCY_CACHE_TTL`)\n"
        "- Кэш защищён `asyncio.Lock` - без race condition при параллельных запросах\n"
        "- Если API ЦБ недоступен - возвращается **503**"
    ),
    responses={
        200: {"description": "Метрики в USD"},
        503: {"description": "API ЦБ РФ недоступен"},
    },
)
async def summary_usd(
    date_from: date = Query(
        ..., description="Начало периода (YYYY-MM-DD)", examples=["2025-03-01"]
    ),
    date_to: date = Query(..., description="Конец периода (YYYY-MM-DD)", examples=["2025-03-31"]),
    marketplace: Marketplace | None = Query(None, description="Фильтр по маркетплейсу"),
    group_by: GroupBy | None = Query(
        None,
        description="Группировка: `marketplace` | `date` | `status`",
    ),
    db: Session = Depends(get_db),
):
    try:
        rate = await get_usd_rate()
    except Exception as exc:
        logger.error("CBR API error: {}", exc)
        raise HTTPException(
            status_code=503,
            detail="Не удалось получить курс валют от ЦБ РФ. Попробуйте позже",
        ) from exc

    result = get_summary(
        db,
        date_from,
        date_to,
        marketplace.value if marketplace else None,
        group_by.value if group_by else None,
    )

    def convert(metrics: SummaryMetrics) -> SummaryMetrics:
        return metrics.model_copy(
            update={
                "total_revenue": round(metrics.total_revenue / rate, 2),
                "total_cost": round(metrics.total_cost / rate, 2),
                "gross_profit": round(metrics.gross_profit / rate, 2),
                "avg_order_value": round(metrics.avg_order_value / rate, 2),
            }
        )

    if result.get("overall"):
        result["overall"] = convert(result["overall"])
    if result.get("groups"):
        result["groups"] = [
            GroupedSummary(group=g.group, metrics=convert(g.metrics)) for g in result["groups"]
        ]

    logger.info("GET /analytics/summary-usd - rate={} RUB/USD", rate)
    return SummaryResponse(**result)


@router.get(
    "/top-products",
    response_model=TopProductsResponse,
    summary="Топ продуктов за период",
    description=(
        "Возвращает топ продуктов, отсортированных по выручке, "
        "количеству или прибыли.\n\n"
        "Учитываются **только delivered-заказы**"
    ),
    responses={200: {"description": "Список топ-продуктов"}},
)
def top_products(
    date_from: date = Query(
        ..., description="Начало периода (YYYY-MM-DD)", examples=["2025-03-01"]
    ),
    date_to: date = Query(..., description="Конец периода (YYYY-MM-DD)", examples=["2025-03-31"]),
    sort_by: SortBy = Query(
        SortBy.revenue,
        description="Сортировка: `revenue` | `quantity` | `profit`",
    ),
    limit: int = Query(10, ge=1, le=100, description="Количество продуктов"),
    db: Session = Depends(get_db),
):
    logger.info(
        "GET /analytics/top-products - {}-{}, sort={}, limit={}",
        date_from,
        date_to,
        sort_by.value,
        limit,
    )
    products = get_top_products(db, date_from, date_to, sort_by.value, limit)
    return TopProductsResponse(products=products)


@router.post(
    "/upload-csv",
    response_model=CsvUploadResult,
    summary="Загрузка продаж из CSV-файла",
    description=(
        "Принимает CSV-файл (`multipart/form-data`), парсит через **Pandas**, "
        "валидирует каждую строку по тем же правилам, что и `POST /sales`.\n\n"
        "**Ожидаемые колонки:** `order_id`, `marketplace`, `product_name`, "
        "`quantity`, `price`, `cost_price`, `status`, `sold_at`.\n\n"
        "Возвращает количество загруженных строк и список ошибок с номерами строк CSV"
    ),
    responses={
        200: {"description": "Результат загрузки CSV"},
        400: {"description": "Невозможно прочитать CSV-файл"},
    },
)
async def upload_csv(file: UploadFile, db: Session = Depends(get_db)):
    logger.info("POST /analytics/upload-csv - file={}", file.filename)
    content = await file.read()
    try:
        return import_sales_from_csv(db, content)
    except CsvParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
