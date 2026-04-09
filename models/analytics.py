from pydantic import BaseModel, Field
from enum import Enum


class GroupBy(str, Enum):
    """Поддерживаемые поля для группировки метрик"""
    marketplace = "marketplace"
    date = "date"
    status = "status"


class SortBy(str, Enum):
    """Поддерживаемые поля для сортировки топ-продуктов"""
    revenue = "revenue"
    quantity = "quantity"
    profit = "profit"


class SummaryMetrics(BaseModel):
    """Агрегированные метрики продаж за период"""

    total_revenue: float = Field(
        ...,
        json_schema_extra={"examples": [125000.00]},
        description="Выручка (price * quantity) для delivered-заказов",
    )
    total_cost: float = Field(
        ...,
        json_schema_extra={"examples": [45000.00]},
        description="Себестоимость (cost_price * quantity) для delivered-заказов",
    )
    gross_profit: float = Field(
        ...,
        json_schema_extra={"examples": [80000.00]},
        description="Валовая прибыль (revenue - cost)",
    )
    margin_percent: float = Field(
        ...,
        json_schema_extra={"examples": [64.0]},
        description="Маржинальность ((profit / revenue) * 100)",
    )
    total_orders: int = Field(
        ...,
        json_schema_extra={"examples": [18]},
        description="Количество уникальных delivered-заказов",
    )
    avg_order_value: float = Field(
        ...,
        json_schema_extra={"examples": [6944.44]},
        description="Средний чек (revenue / total_orders)",
    )
    return_rate: float = Field(
        ...,
        json_schema_extra={"examples": [10.0]},
        description="Доля возвратов ((returned / (delivered + returned)) * 100)",
    )


class GroupedSummary(BaseModel):
    """Метрики, сгруппированные по одному значению (маркетплейс, дата, статус)"""

    group: str = Field(
        ...,
        json_schema_extra={"examples": ["ozon"]},
        description="Значение группировки",
    )
    metrics: SummaryMetrics


class SummaryResponse(BaseModel):
    """Ответ эндпоинта /analytics/summary

    Если задан group_by - возвращается список groups, overall == null.
    Иначе - overall-метрики, groups == null.
    """

    groups: list[GroupedSummary] | None = Field(
        None,
        description="Метрики по группам (если задан group_by)",
    )
    overall: SummaryMetrics | None = Field(
        None,
        description="Общие метрики (если group_by не задан)",
    )


class TopProduct(BaseModel):
    """Информация о продукте в топе"""

    product_name: str = Field(..., json_schema_extra={"examples": ["Наушники TWS"]})
    total_revenue: float = Field(..., json_schema_extra={"examples": [12500.00]})
    total_quantity: int = Field(..., json_schema_extra={"examples": [5]})
    total_profit: float = Field(..., json_schema_extra={"examples": [8500.00]})


class TopProductsResponse(BaseModel):
    """Ответ эндпоинта /analytics/top-products"""

    products: list[TopProduct]


class CsvUploadResult(BaseModel):
    """Результат загрузки CSV-файла"""

    loaded: int = Field(
        ...,
        json_schema_extra={"examples": [18]},
        description="Успешно загруженных строк",
    )
    errors_count: int = Field(
        ...,
        json_schema_extra={"examples": [2]},
        description="Количество строк с ошибками",
    )
    errors: list[str] = Field(
        ...,
        json_schema_extra={
            "examples": [["Строка 5: marketplace - недопустимое значение"]]
        },
        description="Список ошибок с номерами строк",
    )
