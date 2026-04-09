"""Тесты эндпоинтов /analytics/summary и /analytics/top-products"""

from fastapi.testclient import TestClient

from main import app
from tests.conftest import SALE_DATA

client = TestClient(app)

PERIOD = {"date_from": "2025-01-01", "date_to": "2025-12-31"}


def _seed_mixed():
    """Добавить delivered + returned + cancelled продажи"""
    client.post(
        "/sales",
        json=[
            SALE_DATA,
            {**SALE_DATA, "order_id": "ORD-002", "status": "returned"},
            {**SALE_DATA, "order_id": "ORD-003", "status": "cancelled"},
        ],
    )


class TestSummary:
    def test_empty_db_returns_zeros(self):
        resp = client.get("/analytics/summary", params=PERIOD)
        assert resp.status_code == 200
        m = resp.json()["overall"]
        assert m["total_revenue"] == 0
        assert m["total_orders"] == 0

    def test_basic_metrics(self):
        _seed_mixed()
        resp = client.get("/analytics/summary", params=PERIOD)
        m = resp.json()["overall"]
        # delivered: 450*3 = 1350 revenue, 120*3 = 360 cost
        assert m["total_revenue"] == 1350.0
        assert m["total_cost"] == 360.0
        assert m["gross_profit"] == 990.0
        assert m["total_orders"] == 1
        assert m["avg_order_value"] == 1350.0

    def test_return_rate(self):
        _seed_mixed()
        resp = client.get("/analytics/summary", params=PERIOD)
        m = resp.json()["overall"]
        # 1 returned / (1 delivered + 1 returned) = 50%
        assert m["return_rate"] == 50.0

    def test_margin_percent(self):
        _seed_mixed()
        resp = client.get("/analytics/summary", params=PERIOD)
        m = resp.json()["overall"]
        expected_margin = round((990.0 / 1350.0) * 100, 2)
        assert m["margin_percent"] == expected_margin

    def test_group_by_status(self):
        _seed_mixed()
        resp = client.get("/analytics/summary", params={**PERIOD, "group_by": "status"})
        data = resp.json()
        assert data["groups"] is not None
        assert data["overall"] is None
        group_names = {g["group"] for g in data["groups"]}
        assert "delivered" in group_names

    def test_group_by_marketplace(self):
        client.post(
            "/sales",
            json=[
                SALE_DATA,
                {**SALE_DATA, "order_id": "ORD-002", "marketplace": "wildberries"},
            ],
        )
        resp = client.get(
            "/analytics/summary", params={**PERIOD, "group_by": "marketplace"}
        )
        groups = resp.json()["groups"]
        assert len(groups) == 2

    def test_group_by_date(self):
        client.post(
            "/sales",
            json=[
                {**SALE_DATA, "sold_at": "2025-03-01"},
                {**SALE_DATA, "order_id": "ORD-002", "sold_at": "2025-03-02"},
            ],
        )
        resp = client.get("/analytics/summary", params={**PERIOD, "group_by": "date"})
        groups = resp.json()["groups"]
        assert len(groups) == 2

    def test_filter_by_marketplace(self):
        client.post(
            "/sales",
            json=[
                SALE_DATA,
                {
                    **SALE_DATA,
                    "order_id": "ORD-002",
                    "marketplace": "wildberries",
                    "price": 1000,
                },
            ],
        )
        resp = client.get(
            "/analytics/summary", params={**PERIOD, "marketplace": "ozon"}
        )
        m = resp.json()["overall"]
        assert m["total_revenue"] == 1350.0  # only ozon

    def test_date_range_filtering(self):
        client.post(
            "/sales",
            json=[
                {**SALE_DATA, "sold_at": "2025-01-01"},
                {**SALE_DATA, "order_id": "ORD-002", "sold_at": "2025-06-01"},
            ],
        )
        resp = client.get(
            "/analytics/summary",
            params={
                "date_from": "2025-05-01",
                "date_to": "2025-12-31",
            },
        )
        assert resp.json()["overall"]["total_orders"] == 1


class TestTopProducts:
    def test_empty_db(self):
        resp = client.get("/analytics/top-products", params=PERIOD)
        assert resp.status_code == 200
        assert resp.json()["products"] == []

    def test_basic_top(self):
        _seed_mixed()
        resp = client.get("/analytics/top-products", params=PERIOD)
        products = resp.json()["products"]
        assert len(products) >= 1
        assert products[0]["product_name"] == "Кабель USB-C"
        assert products[0]["total_revenue"] == 1350.0

    def test_sort_by_quantity(self):
        client.post(
            "/sales",
            json=[
                {**SALE_DATA, "product_name": "A", "quantity": 10, "price": 10},
                {
                    **SALE_DATA,
                    "order_id": "ORD-002",
                    "product_name": "B",
                    "quantity": 1,
                    "price": 1000,
                },
            ],
        )
        resp = client.get(
            "/analytics/top-products", params={**PERIOD, "sort_by": "quantity"}
        )
        products = resp.json()["products"]
        assert products[0]["product_name"] == "A"

    def test_sort_by_profit(self):
        client.post(
            "/sales",
            json=[
                {
                    **SALE_DATA,
                    "product_name": "A",
                    "quantity": 1,
                    "price": 100,
                    "cost_price": 10,
                },
                {
                    **SALE_DATA,
                    "order_id": "ORD-002",
                    "product_name": "B",
                    "quantity": 1,
                    "price": 1000,
                    "cost_price": 999,
                },
            ],
        )
        resp = client.get(
            "/analytics/top-products", params={**PERIOD, "sort_by": "profit"}
        )
        products = resp.json()["products"]
        assert products[0]["product_name"] == "A"

    def test_limit(self):
        batch = [
            {**SALE_DATA, "order_id": f"ORD-{i:03d}", "product_name": f"Product-{i}"}
            for i in range(5)
        ]
        client.post("/sales", json=batch)
        resp = client.get("/analytics/top-products", params={**PERIOD, "limit": 3})
        assert len(resp.json()["products"]) == 3

    def test_excludes_non_delivered(self):
        client.post(
            "/sales",
            json=[
                {**SALE_DATA, "status": "returned"},
                {**SALE_DATA, "order_id": "ORD-002", "status": "cancelled"},
            ],
        )
        resp = client.get("/analytics/top-products", params=PERIOD)
        assert resp.json()["products"] == []
