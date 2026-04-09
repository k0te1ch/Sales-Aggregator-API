"""Тесты валидации Pydantic-моделей"""

from datetime import date

import pytest
from pydantic import ValidationError

from models.sale import SaleCreate

VALID = {
    "order_id": "ORD-001",
    "marketplace": "ozon",
    "product_name": "Кабель USB-C",
    "quantity": 3,
    "price": 450.00,
    "cost_price": 120.00,
    "status": "delivered",
    "sold_at": "2025-03-15",
}


class TestSaleCreateValidation:
    def test_valid_sale(self):
        sale = SaleCreate(**VALID)
        assert sale.order_id == "ORD-001"
        assert sale.marketplace.value == "ozon"
        assert sale.sold_at == date(2025, 3, 15)

    def test_all_marketplaces(self):
        for mp in ("ozon", "wildberries", "yandex_market"):
            sale = SaleCreate(**{**VALID, "marketplace": mp})
            assert sale.marketplace.value == mp

    def test_all_statuses(self):
        for st in ("delivered", "returned", "cancelled"):
            sale = SaleCreate(**{**VALID, "status": st})
            assert sale.status.value == st

    def test_invalid_marketplace_rejected(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "marketplace": "amazon"})

    def test_invalid_status_rejected(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "status": "pending"})

    def test_price_must_be_positive(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "price": 0})
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "price": -10})

    def test_cost_price_must_be_positive(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "cost_price": 0})
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "cost_price": -5})

    def test_quantity_must_be_at_least_1(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "quantity": 0})
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "quantity": -1})

    def test_sold_at_future_rejected(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "sold_at": "2099-01-01"})

    def test_sold_at_today_accepted(self):
        sale = SaleCreate(**{**VALID, "sold_at": date.today().isoformat()})
        assert sale.sold_at == date.today()

    def test_empty_order_id_rejected(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "order_id": ""})

    def test_empty_product_name_rejected(self):
        with pytest.raises(ValidationError):
            SaleCreate(**{**VALID, "product_name": ""})
