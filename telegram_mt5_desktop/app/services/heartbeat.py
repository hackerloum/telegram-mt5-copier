"""Ping a Healthchecks-style URL while MT5 and Telegram are both healthy."""

from __future__ import annotations

import logging
import time
import urllib.request

logger = logging.getLogger("telegram_mt5_copier.alerts")


class Heartbeat:
    def __init__(self, opener=None, clock=None):
        self._opener = opener or urllib.request.urlopen
        self._clock = clock or time.monotonic
        self._last = 0.0

    def ping_if_due(self, url: str, healthy: bool, interval: float = 60.0) -> bool:
        if not healthy:
            return False
        target = _http_url(url)
        if not target:
            return False
        now = self._clock()
        if now - self._last < interval:
            return False
        self._last = now
        try:
            request = urllib.request.Request(target, headers={"User-Agent": "tg-mt5-copier"})
            response = self._opener(request, timeout=8)
            try:
                response.read()
            finally:
                close = getattr(response, "close", None)
                if close:
                    close()
            return True
        except Exception as exc:
            logger.warning("Heartbeat ping failed: %s", type(exc).__name__)
            return False


def _http_url(url: str) -> str:
    target = str(url or "").strip()
    if target.startswith("https://") or target.startswith("http://"):
        return target
    return ""
