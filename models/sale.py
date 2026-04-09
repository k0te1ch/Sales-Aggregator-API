from datetime import date
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Marketplace(str, Enum):
    """Поддерживаемые маркетплейсы"""

    ozon = "ozon"
    wildberries = "wildberries"
    yandex_market = "yandex_market"


class Status(str, Enum):
    """Статус заказа"""

    delivered = "delivered"
    returned = "returned"
    cancelled = "cancelled"


class SaleCreate(BaseModel):
    """Модель для создания записи о продаже

    Все поля обязательны. Валидация:
    - marketplace - только ozon / wildberries / yandex_market
    - price, cost_price > 0
    - quantity >= 1
    - sold_at - не из будущего
    """

    order_id: str = Field(
        ...,
        min_length=1,
        json_schema_extra={"examples": ["ORD-001"]},
        description="Уникальный идентификатор заказа",
    )
    marketplace: Marketplace = Field(
        ...,
        json_schema_extra={"examples": ["ozon"]},
        description="Маркетплейс: ozon | wildberries | yandex_market",
    )
    product_name: str = Field(
        ...,
        min_length=1,
        json_schema_extra={"examples": ["Кабель USB-C"]},
        description="Название товара",
    )
    quantity: int = Field(
        ...,
        ge=1,
        json_schema_extra={"examples": [3]},
        description="Количество единиц товара (>= 1)",
    )
    price: float = Field(
        ...,
        gt=0,
        json_schema_extra={"examples": [450.00]},
        description="Цена за штуку в рублях (> 0)",
    )
    cost_price: float = Field(
        ...,
        gt=0,
        json_schema_extra={"examples": [120.00]},
        description="Себестоимость за штуку в рублях (> 0)",
    )
    status: Status = Field(
        ...,
        json_schema_extra={"examples": ["delivered"]},
        description="Статус заказа: delivered | returned | cancelled",
    )
    sold_at: date = Field(
        ...,
        json_schema_extra={"examples": ["2025-03-15"]},
        description="Дата продажи в формате YYYY-MM-DD (не из будущего)",
    )

    @field_validator("sold_at")
    @classmethod
    def sold_at_not_in_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("sold_at не может быть датой из будущего")
        return v


class SaleResponse(SaleCreate):
    """Модель продажи в ответе API - все поля из SaleCreate + id записи"""

    id: int = Field(..., description="ID записи в базе данных")

    model_config = {"from_attributes": True}


class SalesBatchResult(BaseModel):
    """Результат batch-загрузки продаж"""

    added: int = Field(
        ...,
        json_schema_extra={"examples": [5]},
        description="Количество добавленных записей",
    )
    duplicates: list[str] = Field(
        default_factory=list,
        description="Список order_id, пропущенных как дубликаты",
    )


class PaginatedSales(BaseModel):
    """Постраничный список продаж"""

    items: list[SaleResponse] = Field(
        ..., description="Список продаж на текущей странице"
    )
    total: int = Field(
        ...,
        json_schema_extra={"examples": [42]},
        description="Общее количество записей",
    )
    page: int = Field(
        ..., json_schema_extra={"examples": [1]}, description="Текущая страница"
    )
    page_size: int = Field(
        ..., json_schema_extra={"examples": [20]}, description="Размер страницы"
    )
    pages: int = Field(
        ..., json_schema_extra={"examples": [3]}, description="Общее количество страниц"
    )
