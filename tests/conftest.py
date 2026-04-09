import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app

TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=TEST_ENGINE, autoflush=False, autocommit=False)

Base.metadata.create_all(bind=TEST_ENGINE)


def _override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture(autouse=True)
def _clean_db():
    """Очистить все строки перед каждым тестом"""
    with TEST_ENGINE.connect() as conn:
        conn.execute(text("DELETE FROM sales"))
        conn.commit()
    yield


@pytest.fixture()
def db():
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


SALE_DATA = {
    "order_id": "ORD-001",
    "marketplace": "ozon",
    "product_name": "Кабель USB-C",
    "quantity": 3,
    "price": 450.00,
    "cost_price": 120.00,
    "status": "delivered",
    "sold_at": "2025-03-15",
}
