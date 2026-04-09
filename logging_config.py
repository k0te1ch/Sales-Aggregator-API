import sys

from loguru import logger

from config import settings


def setup_logging() -> None:
    """Настройка loguru с двумя приёмниками: цветной stdout и JSON-файл с ротацией"""
    logger.remove()

    logger.add(
        sys.stdout,
        level=settings.log_level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> — "
            "<level>{message}</level>"
        ),
        colorize=True,
    )

    if settings.log_json:
        logger.add(
            "logs/app.log",
            level=settings.log_level,
            serialize=True,
            rotation="10 MB",
            retention="7 days",
            compression="zip",
        )
