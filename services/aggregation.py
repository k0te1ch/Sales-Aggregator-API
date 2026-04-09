from datetime import date

import pandas as pd
from loguru import logger
from sqlalchemy.orm import Session

from models.analytics import GroupedSummary, SortBy, SummaryMetrics, TopProduct
from services.storage import get_filtered_sales


def _build_df(
    db: Session,
    date_from: date,
    date_to: date,
    marketplace: str | None = None,
) -> pd.DataFrame:
    """Получить продажи из БД по фильтрам и вернуть DataFrame"""
    rows = get_filtered_sales(
        db,
        marketplace=marketplace,
        date_from=date_from,
        date_to=date_to,
    )
    if not rows:
        return pd.DataFrame()
    data = [
        {
            "order_id": r.order_id,
            "marketplace": r.marketplace,
            "product_name": r.product_name,
            "quantity": r.quantity,
            "price": r.price,
            "cost_price": r.cost_price,
            "status": r.status,
            "sold_at": r.sold_at,
        }
        for r in rows
    ]
    df = pd.DataFrame(data)
    logger.debug("Built DataFrame with {} rows for {}-{}", len(df), date_from, date_to)
    return df


def _calc_metrics(df: pd.DataFrame) -> SummaryMetrics:
    """Рассчитать агрегированные метрики по срезу DataFrame"""
    delivered = df[df["status"] == "delivered"]
    returned = df[df["status"] == "returned"]

    revenue = float((delivered["price"] * delivered["quantity"]).sum())
    cost = float((delivered["cost_price"] * delivered["quantity"]).sum())
    profit = revenue - cost
    margin = (profit / revenue * 100) if revenue else 0.0
    total_orders = int(delivered["order_id"].nunique())
    avg_order = (revenue / total_orders) if total_orders else 0.0
    delivered_count = len(delivered)
    returned_count = len(returned)
    denom = delivered_count + returned_count
    return_rate = (returned_count / denom * 100) if denom else 0.0

    return SummaryMetrics(
        total_revenue=round(revenue, 2),
        total_cost=round(cost, 2),
        gross_profit=round(profit, 2),
        margin_percent=round(margin, 2),
        total_orders=total_orders,
        avg_order_value=round(avg_order, 2),
        return_rate=round(return_rate, 2),
    )


def _empty_metrics() -> SummaryMetrics:
    """Фабрика пустых метрик - новый объект на каждый вызов"""
    return SummaryMetrics(
        total_revenue=0.0,
        total_cost=0.0,
        gross_profit=0.0,
        margin_percent=0.0,
        total_orders=0,
        avg_order_value=0.0,
        return_rate=0.0,
    )


def get_summary(
    db: Session,
    date_from: date,
    date_to: date,
    marketplace: str | None = None,
    group_by: str | None = None,
) -> dict:
    """Вернуть агрегированные метрики, опционально с группировкой"""
    df = _build_df(db, date_from, date_to, marketplace)
    if df.empty:
        return {"overall": _empty_metrics(), "groups": None}

    if group_by and group_by in ("marketplace", "date", "status"):
        col = "sold_at" if group_by == "date" else group_by
        groups = []
        for name, sub in df.groupby(col):
            # При group_by=date ключ может быть date, pd.Timestamp или datetime
            # Приводим всё к YYYY-MM-DD, чтобы Pydantic-сериализация не ругалась
            group_key = pd.Timestamp(name).date().isoformat() if group_by == "date" else str(name)
            groups.append(GroupedSummary(group=group_key, metrics=_calc_metrics(sub)))
        logger.info("Summary grouped by '{}': {} groups", group_by, len(groups))
        return {"groups": groups, "overall": None}

    return {"overall": _calc_metrics(df), "groups": None}


def get_top_products(
    db: Session,
    date_from: date,
    date_to: date,
    sort_by: SortBy = SortBy.revenue,
    limit: int = 10,
) -> list[TopProduct]:
    """Вернуть топ продуктов с сортировкой по выручке/количеству/прибыли"""
    df = _build_df(db, date_from, date_to)
    if df.empty:
        return []

    delivered = df[df["status"] == "delivered"].copy()
    if delivered.empty:
        return []

    delivered["revenue"] = delivered["price"] * delivered["quantity"]
    delivered["profit"] = (delivered["price"] - delivered["cost_price"]) * delivered["quantity"]

    agg = (
        delivered.groupby("product_name")
        .agg(
            total_revenue=("revenue", "sum"),
            total_quantity=("quantity", "sum"),
            total_profit=("profit", "sum"),
        )
        .reset_index()
    )

    sort_col = {
        "revenue": "total_revenue",
        "quantity": "total_quantity",
        "profit": "total_profit",
    }.get(sort_by, "total_revenue")

    agg = agg.sort_values(sort_col, ascending=False).head(limit)
    logger.info("Top products: {} items, sorted by '{}'", len(agg), sort_by)
    return [
        TopProduct(
            product_name=row["product_name"],
            total_revenue=round(row["total_revenue"], 2),
            total_quantity=int(row["total_quantity"]),
            total_profit=round(row["total_profit"], 2),
        )
        for _, row in agg.iterrows()
    ]
