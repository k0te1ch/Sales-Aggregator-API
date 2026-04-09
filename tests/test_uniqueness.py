"""Тесты уникальности order_id"""

from fastapi.testclient import TestClient

from main import app
from tests.conftest import SALE_DATA

client = TestClient(app)


class TestOrderIdUniqueness:
    def test_duplicate_order_id_skipped(self):
        """Дубликат order_id в одном батче должен быть пропущен"""
        batch = [SALE_DATA, SALE_DATA]
        resp = client.post("/sales", json=batch)
        assert resp.status_code == 201
        data = resp.json()
        assert data["added"] == 1
        assert data["duplicates"] == ["ORD-001"]

    def test_duplicate_across_requests(self):
        """order_id, уже существующий в БД, должен быть пропущен"""
        client.post("/sales", json=[SALE_DATA])
        resp = client.post("/sales", json=[SALE_DATA])
        data = resp.json()
        assert data["added"] == 0
        assert data["duplicates"] == ["ORD-001"]

    def test_mixed_new_and_duplicate(self):
        """Батч с новыми и дублирующимися order_id"""
        client.post("/sales", json=[SALE_DATA])
        batch = [
            {**SALE_DATA, "order_id": "ORD-NEW"},
            SALE_DATA,  # duplicate
        ]
        resp = client.post("/sales", json=batch)
        data = resp.json()
        assert data["added"] == 1
        assert data["duplicates"] == ["ORD-001"]

    def test_db_has_no_duplicates(self):
        """После вставки дубликатов в БД должны быть только уникальные записи"""
        batch = [SALE_DATA, SALE_DATA]
        client.post("/sales", json=batch)
        resp = client.get("/sales")
        assert resp.json()["total"] == 1

    def test_csv_duplicate_order_id(self):
        """Загрузка CSV должна сообщать о дубликатах order_id"""
        client.post("/sales", json=[SALE_DATA])
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-001,ozon,Test Product,1,100,50,delivered,2025-03-01\n"
            "ORD-NEW,ozon,New Product,1,200,80,delivered,2025-03-02\n"
        )
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("test.csv", csv.encode(), "text/csv")},
        )
        data = resp.json()
        assert data["loaded"] == 1
        assert data["errors_count"] == 1
        assert "ORD-001" in data["errors"][0]
        assert "уже существует" in data["errors"][0]

    def test_no_duplicates_field_when_all_unique(self):
        """Когда все order_id уникальны, список дубликатов должен быть пуст"""
        batch = [
            {**SALE_DATA, "order_id": "ORD-A"},
            {**SALE_DATA, "order_id": "ORD-B"},
        ]
        resp = client.post("/sales", json=batch)
        data = resp.json()
        assert data["added"] == 2
        assert data["duplicates"] == []
