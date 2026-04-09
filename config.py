from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_title: str = "Sales Aggregator API"
    app_description: str = (
        "REST API для загрузки, хранения и агрегации данных "
        "о продажах с маркетплейсов (Ozon, Wildberries, Yandex Market)\n\n"
        "## Возможности\n"
        "- Добавление продаж поштучно и пакетом (batch)\n"
        "- Загрузка из CSV-файлов\n"
        "- Фильтрация и пагинация\n"
        "- Агрегированная аналитика по периодам с группировкой\n"
        "- Конвертация метрик в USD по курсу ЦБ РФ\n"
        "- Топ продуктов по выручке / количеству / прибыли"
    )
    app_version: str = "1.0.0"

    database_url: str = "sqlite:///./sales.db"

    cbr_api_url: str = "https://www.cbr-xml-daily.ru/daily_json.js"
    currency_cache_ttl: int = 3600

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = True

    page_size_default: int = 20
    page_size_max: int = 100


settings = Settings()
