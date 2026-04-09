"""Currency rate service - async with TTL cache and asyncio.Lock

asyncio.Lock гарантирует, что при одновременных запросах к /analytics/summary-usd
только один корутин обращается к API ЦБ РФ, а остальные ждут и получают
закэшированный результат (no thundering herd / race condition)
"""

import asyncio
import time

import httpx
from loguru import logger

from config import settings

_cache: dict = {"rate": None, "fetched_at": 0.0}
_lock = asyncio.Lock()


async def get_usd_rate() -> float:
    """Return RUB per 1 USD from CBR daily API

    - Кэш живёт currency_cache_ttl секунд (по умолчанию 3600 = 1 час)
    - asyncio.Lock предотвращает thundering-herd: если N запросов
    приходят одновременно при протухшем кэше, только первый идёт в сеть,
    остальные дожидаются и берут из кэша
    """
    async with _lock:
        now = time.time()
        if (
            _cache["rate"] is not None
            and (now - _cache["fetched_at"]) < settings.currency_cache_ttl
        ):
            logger.debug("USD rate cache hit: {}", _cache["rate"])
            return _cache["rate"]

        logger.info("Fetching USD rate from {}", settings.cbr_api_url)
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(settings.cbr_api_url)
            resp.raise_for_status()
            data = resp.json()

        rate = float(data["Valute"]["USD"]["Value"])
        _cache["rate"] = rate
        _cache["fetched_at"] = now
        logger.info("USD rate fetched: {} RUB/USD", rate)
        return rate


def reset_cache() -> None:
    """Reset currency cache (used in tests)"""
    _cache["rate"] = None
    _cache["fetched_at"] = 0.0
