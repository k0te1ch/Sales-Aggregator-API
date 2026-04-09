from datetime import date

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from database import SaleRow
from models.sale import SaleCreate


class AddSalesResult:
    """Результат batch-вставки с отслеживанием дубликатов"""

    def __init__(self, added: int, duplicates: list[str]):
        self.added = added
        self.duplicates = duplicates


def add_sales(db: Session, sales: list[SaleCreate]) -> AddSalesResult:
    """Вставить пачку продаж в БД, пропуская дубликаты по order_id"""
    if not sales:
        return AddSalesResult(added=0, duplicates=[])

    incoming_ids = [s.order_id for s in sales]
    existing = {
        row.order_id
        for row in db.query(SaleRow.order_id)
        .filter(SaleRow.order_id.in_(incoming_ids))
        .all()
    }

    duplicates: list[str] = []
    rows: list[SaleRow] = []
    seen: set[str] = set()

    for s in sales:
        if s.order_id in existing or s.order_id in seen:
            duplicates.append(s.order_id)
            continue
        seen.add(s.order_id)
        rows.append(
            SaleRow(
                order_id=s.order_id,
                marketplace=s.marketplace.value,
                product_name=s.product_name,
                quantity=s.quantity,
                price=s.price,
                cost_price=s.cost_price,
                status=s.status.value,
                sold_at=s.sold_at,
            )
        )

    if rows:
        db.add_all(rows)
        db.commit()

    logger.info(
        "Inserted {} sale(s), skipped {} duplicate(s)", len(rows), len(duplicates)
    )
    return AddSalesResult(added=len(rows), duplicates=duplicates)


def _build_sales_query(
    *,
    marketplace: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Select:
    """Построить SELECT с фильтрами, без пагинации и сортировки"""
    stmt = select(SaleRow)
    if marketplace:
        stmt = stmt.where(SaleRow.marketplace == marketplace)
    if status:
        stmt = stmt.where(SaleRow.status == status)
    if date_from:
        stmt = stmt.where(SaleRow.sold_at >= date_from)
    if date_to:
        stmt = stmt.where(SaleRow.sold_at <= date_to)
    return stmt


def get_filtered_sales(
    db: Session,
    *,
    marketplace: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[SaleRow]:
    """Вернуть все отфильтрованные продажи (используется в агрегации)"""
    stmt = _build_sales_query(
        marketplace=marketplace,
        status=status,
        date_from=date_from,
        date_to=date_to,
    ).order_by(SaleRow.id)
    return list(db.scalars(stmt).all())


def get_paginated_sales(
    db: Session,
    *,
    marketplace: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[SaleRow], int]:
    """Вернуть страницу продаж и общее количество записей по фильтру.

    Total считается отдельным SELECT COUNT(*), страница - LIMIT/OFFSET.
    """
    base = _build_sales_query(
        marketplace=marketplace,
        status=status,
        date_from=date_from,
        date_to=date_to,
    )

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    page_stmt = (
        base.order_by(SaleRow.id).limit(page_size).offset((page - 1) * page_size)
    )
    items = list(db.scalars(page_stmt).all())
    return items, total


def clear(db: Session) -> None:
    """Удалить все продажи (используется в тестах)"""
    db.query(SaleRow).delete()
    db.commit()
    logger.debug("Cleared all sales")
