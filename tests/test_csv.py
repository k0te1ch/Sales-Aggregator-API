"""Тесты эндпоинта POST /analytics/upload-csv"""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


class TestCsvUpload:
    def test_valid_csv(self):
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-100,ozon,Test Product,1,100,50,delivered,2025-03-01\n"
            "ORD-101,wildberries,Another Product,2,200,80,delivered,2025-03-02\n"
        )
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("test.csv", csv.encode(), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["loaded"] == 2
        assert data["errors_count"] == 0
        assert data["errors"] == []

    def test_csv_rows_appear_in_sales(self):
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-200,ozon,Widget,5,300,100,delivered,2025-03-05\n"
        )
        client.post(
            "/analytics/upload-csv", files={"file": ("t.csv", csv.encode(), "text/csv")}
        )
        resp = client.get("/sales")
        items = resp.json()["items"]
        assert any(s["order_id"] == "ORD-200" for s in items)

    def test_invalid_marketplace_in_csv(self):
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-300,amazon,Bad Product,1,100,50,delivered,2025-03-01\n"
        )
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("bad.csv", csv.encode(), "text/csv")},
        )
        data = resp.json()
        assert data["loaded"] == 0
        assert data["errors_count"] == 1
        assert "Строка 2" in data["errors"][0]

    def test_mixed_valid_and_invalid(self):
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-400,ozon,Good,1,100,50,delivered,2025-03-01\n"
            "ORD-401,amazon,Bad,1,100,50,delivered,2025-03-01\n"
            "ORD-402,wildberries,Good2,2,200,80,delivered,2025-03-02\n"
        )
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("mix.csv", csv.encode(), "text/csv")},
        )
        data = resp.json()
        assert data["loaded"] == 2
        assert data["errors_count"] == 1

    def test_invalid_csv_format(self):
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("bad.csv", b"not,a,valid\x00csv\x00binary", "text/csv")},
        )
        # Should either parse partially or return 400
        assert resp.status_code in (200, 400)

    def test_negative_price_in_csv(self):
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-500,ozon,Item,1,-100,50,delivered,2025-03-01\n"
        )
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("neg.csv", csv.encode(), "text/csv")},
        )
        data = resp.json()
        assert data["loaded"] == 0
        assert data["errors_count"] == 1

    def test_zero_quantity_in_csv(self):
        csv = (
            "order_id,marketplace,product_name,quantity,price,cost_price,status,sold_at\n"
            "ORD-600,ozon,Item,0,100,50,delivered,2025-03-01\n"
        )
        resp = client.post(
            "/analytics/upload-csv",
            files={"file": ("zero.csv", csv.encode(), "text/csv")},
        )
        data = resp.json()
        assert data["loaded"] == 0
        assert data["errors_count"] == 1


class TestHealthCheck:
    def test_root(self):
        resp = client.get("/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data
