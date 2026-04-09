"""Тесты сервиса валют и эндпоинта /analytics/summary-usd"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from main import app
from services.currency import reset_cache
from tests.conftest import SALE_DATA

client = TestClient(app)

PERIOD = {"date_from": "2025-01-01", "date_to": "2025-12-31"}


@pytest.fixture(autouse=True)
def _reset_currency_cache():
    reset_cache()
    yield
    reset_cache()


class TestSummaryUsd:
    @patch(
        "routers.analytics.get_usd_rate",
        new_callable=AsyncMock,
        return_value=90.0,
    )
    def test_converts_to_usd(self, mock_rate):
        client.post("/sales", json=[SALE_DATA])
        resp = client.get("/analytics/summary-usd", params=PERIOD)
        assert resp.status_code == 200
        m = resp.json()["overall"]
        # revenue=1350 RUB / 90 = 15.0 USD
        assert m["total_revenue"] == 15.0
        # cost=360 RUB / 90 = 4.0 USD
        assert m["total_cost"] == 4.0
        # profit=990 / 90 = 11.0
        assert m["gross_profit"] == 11.0

    @patch(
        "routers.analytics.get_usd_rate",
        new_callable=AsyncMock,
        return_value=90.0,
    )
    def test_margin_and_return_rate_unchanged(self, mock_rate):
        """margin_percent и return_rate - проценты, не конвертируются"""
        client.post(
            "/sales",
            json=[
                SALE_DATA,
                {**SALE_DATA, "order_id": "ORD-002", "status": "returned"},
            ],
        )
        resp = client.get("/analytics/summary-usd", params=PERIOD)
        m = resp.json()["overall"]
        assert m["return_rate"] == 50.0
        assert m["margin_percent"] > 0

    @patch(
        "routers.analytics.get_usd_rate",
        new_callable=AsyncMock,
        side_effect=Exception("timeout"),
    )
    def test_cbr_unavailable_returns_503(self, mock_rate):
        resp = client.get("/analytics/summary-usd", params=PERIOD)
        assert resp.status_code == 503
        assert "ЦБ РФ" in resp.json()["detail"]

    @patch(
        "routers.analytics.get_usd_rate",
        new_callable=AsyncMock,
        return_value=80.0,
    )
    def test_with_group_by(self, mock_rate):
        client.post(
            "/sales",
            json=[
                SALE_DATA,
                {**SALE_DATA, "order_id": "ORD-002", "marketplace": "wildberries"},
            ],
        )
        resp = client.get(
            "/analytics/summary-usd", params={**PERIOD, "group_by": "marketplace"}
        )
        assert resp.status_code == 200
        groups = resp.json()["groups"]
        assert len(groups) == 2
        for g in groups:
            # All monetary values should be divided by 80
            assert g["metrics"]["total_revenue"] == round(1350.0 / 80, 2)
