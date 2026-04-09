"""Импорт продаж из CSV через Pandas

Содержит чистую бизнес-логику, отделённую от HTTP-слоя: парсинг bytes в
DataFrame, построчная валидация через Pydantic, batch-вставка и сборка
отчёта с номерами строк
"""

import io

import pandas as pd
from loguru import logger
from pydantic import ValidationError
from sqlalchemy.orm import Session

from models.analytics import CsvUploadResult
from models.sale import SaleCreate
from services.storage import add_sales


class CsvParseError(Exception):
    """Не удалось распарсить CSV-файл (битый контент / неверный формат)"""


def _parse_csv(content: bytes) -> pd.DataFrame:
    """Распарсить байты в DataFrame. Кидает CsvParseError при ошибке"""
    try:
        return pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        logger.error("CSV parse error: {}", exc)
        raise CsvParseError(f"Ошибка чтения CSV: {exc}") from exc


def _row_to_sale(row: pd.Series) -> SaleCreate:
    """Построить SaleCreate из строки DataFrame. Может кинуть ValidationError/ValueError"""
    return SaleCreate(
        order_id=str(row.get("order_id", "")),
        marketplace=row.get("marketplace", ""),
        product_name=str(row.get("product_name", "")),
        quantity=int(row["quantity"]),
        price=float(row["price"]),
        cost_price=float(row["cost_price"]),
        status=row.get("status", ""),
        sold_at=row.get("sold_at", ""),
    )


def _format_validation_error(exc: ValidationError) -> str:
    """Склеить все ошибки Pydantic в одну строку"""
    return "; ".join(
        f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
        for err in exc.errors()
    )


def import_sales_from_csv(db: Session, content: bytes) -> CsvUploadResult:
    """Импортировать продажи из CSV-файла

    Порядок работы:
    1. Распарсить bytes в DataFrame (CsvParseError при битом файле)
    2. Провалидировать каждую строку через SaleCreate, собрать ошибки
    с номерами строк CSV (с учётом заголовка)
    3. Одним batch-ом вставить валидные строки через add_sales
    4. Дубликаты по order_id матчатся обратно на номера строк и
    добавляются в список ошибок
    """
    df = _parse_csv(content)

    errors: list[str] = []
    valid_rows: list[tuple[int, SaleCreate]] = []

    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # +1 за 0-индекс, +1 за заголовок CSV
        try:
            sale = _row_to_sale(row)
            valid_rows.append((row_num, sale))
        except ValidationError as exc:
            errors.append(f"Строка {row_num}: {_format_validation_error(exc)}")
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(f"Строка {row_num}: {exc}")

    result = add_sales(db, [s for _, s in valid_rows])
    dup_ids = set(result.duplicates)

    for row_num, sale in valid_rows:
        if sale.order_id in dup_ids:
            errors.append(
                f"Строка {row_num}: order_id '{sale.order_id}' уже существует"
            )

    logger.info("CSV upload done: loaded={}, errors={}", result.added, len(errors))
    return CsvUploadResult(
        loaded=result.added,
        errors_count=len(errors),
        errors=errors,
    )
