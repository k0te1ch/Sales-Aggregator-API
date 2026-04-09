"""Тесты эндпоинтов POST /sales и GET /sales"""

from fastapi.testclient import TestClient

from main import app
from tests.conftest import SALE_DATA

client = TestClient(app)


class TestPostSales:
    def test_add_single_sale(self):
        resp = client.post("/sales", json=[SALE_DATA])
        assert resp.status_code == 201
        assert resp.json()["added"] == 1

    def test_add_batch(self):
        batch = [
            SALE_DATA,
            {**SALE_DATA, "order_id": "ORD-002", "marketplace": "wildberries"},
            {**SALE_DATA, "order_id": "ORD-003", "marketplace": "yandex_market"},
        ]
        resp = client.post("/sales", json=batch)
        assert resp.json()["added"] == 3

    def test_invalid_marketplace_422(self):
        resp = client.post("/sales", json=[{**SALE_DATA, "marketplace": "amazon"}])
        assert resp.status_code == 422

    def test_negative_price_422(self):
        resp = client.post("/sales", json=[{**SALE_DATA, "price": -10}])
        assert resp.status_code == 422

    def test_zero_price_422(self):
        resp = client.post("/sales", json=[{**SALE_DATA, "price": 0}])
        assert resp.status_code == 422

    def test_zero_quantity_422(self):
        resp = client.post("/sales", json=[{**SALE_DATA, "quantity": 0}])
        assert resp.status_code == 422

    def test_future_date_422(self):
        resp = client.post("/sales", json=[{**SALE_DATA, "sold_at": "2099-01-01"}])
        assert resp.status_code == 422

    def test_missing_field_422(self):
        incomplete = {k: v for k, v in SALE_DATA.items() if k != "order_id"}
        resp = client.post("/sales", json=[incomplete])
        assert resp.status_code == 422

    def test_empty_list_returns_zero(self):
        resp = client.post("/sales", json=[])
        assert resp.status_code == 201
        assert resp.json()["added"] == 0


class TestGetSales:
    def test_empty_db(self):
        resp = client.get("/sales")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["items"] == []

    def test_returns_inserted_sales(self):
        client.post("/sales", json=[SALE_DATA])
        resp = client.get("/sales")
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["order_id"] == "ORD-001"

    def test_filter_by_marketplace(self):
        client.post(
            "/sales",
            json=[
                SALE_DATA,
                {**SALE_DATA, "order_id": "ORD-002", "marketplace": "wildberries"},
            ],
        )
        resp = client.get("/sales", params={"marketplace": "ozon"})
        assert resp.json()["total"] == 1
        assert resp.json()["items"][0]["marketplace"] == "ozon"

    def test_filter_by_status(self):
        client.post(
            "/sales",
            json=[
                SALE_DATA,
                {**SALE_DATA, "order_id": "ORD-002", "status": "returned"},
            ],
        )
        resp = client.get("/sales", params={"status": "returned"})
        assert resp.json()["total"] == 1

    def test_filter_by_date_range(self):
        client.post(
            "/sales",
            json=[
                {**SALE_DATA, "sold_at": "2025-03-01"},
                {**SALE_DATA, "order_id": "ORD-002", "sold_at": "2025-03-20"},
            ],
        )
        resp = client.get(
            "/sales", params={"date_from": "2025-03-15", "date_to": "2025-03-31"}
        )
        assert resp.json()["total"] == 1

    def test_pagination(self):
        batch = [{**SALE_DATA, "order_id": f"ORD-{i:03d}"} for i in range(5)]
        client.post("/sales", json=batch)

        resp = client.get("/sales", params={"page": 1, "page_size": 2})
        data = resp.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5
        assert data["pages"] == 3
        assert data["page"] == 1

    def test_pagination_last_page(self):
        batch = [{**SALE_DATA, "order_id": f"ORD-{i:03d}"} for i in range(5)]
        client.post("/sales", json=batch)

        resp = client.get("/sales", params={"page": 3, "page_size": 2})
        data = resp.json()
        assert len(data["items"]) == 1

    def test_response_has_id_field(self):
        client.post("/sales", json=[SALE_DATA])
        resp = client.get("/sales")
        assert "id" in resp.json()["items"][0]
