"""Telegram Bot API sender.

Messages are queued on a background thread so trading never waits on the
network. Bursts are grouped into one message, sends are paced, and failures
are retried with backoff and then logged.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger("telegram_mt5_copier.alerts")

DEDUPE_WINDOW_SEC = 600
MIN_SEND_INTERVAL_SEC = 1.05
BURST_WINDOW_SEC = 0.35
MAX_BURST = 8
MAX_ATTEMPTS = 4
QUEUE_MAX = 200


class NotificationService:
    def __init__(
        self,
        settings,
        *,
        opener=None,
        sleep=None,
        clock=None,
        start_worker: bool = True,
    ):
        self.settings = settings
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep or time.sleep
        self._clock = clock or time.monotonic
        self._queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._dedupe: dict[str, float] = {}
        self._dedupe_lock = threading.Lock()
        self._last_sent = 0.0
        self.last_error = ""
        self._worker: threading.Thread | None = None
        self._worker_lock = threading.Lock()
        self._allow_worker = start_worker
        if start_worker:
            self._ensure_worker()

    def send(
        self,
        message: str,
        *,
        kind: str | None = None,
        dedupe_key: str | None = None,
    ) -> bool:
        """Enqueue one alert. Returns False when it is dropped. Never raises."""
        try:
            risk = self.settings.all_risk_settings()
        except Exception:
            logger.exception("Could not read alert settings")
            return False
        if not risk.get("telegram_alerts_enabled"):
            return False
        if kind is not None and not risk.get(kind, True):
            return False
        token = str(risk.get("telegram_bot_token") or "").strip()
        chat_id = str(risk.get("telegram_alert_chat_id") or "").strip()
        if not token or not chat_id:
            logger.warning("Telegram alert skipped: bot token or chat id is empty")
            return False
        if dedupe_key and not self._claim_dedupe(dedupe_key):
            logger.info("Suppressed duplicate alert %s", dedupe_key)
            return False
        self._ensure_worker()
        try:
            self._queue.put_nowait((token, chat_id, message))
            return True
        except queue.Full:
            logger.error("Telegram alert queue is full; dropped a message")
            if dedupe_key:
                self._release_dedupe(dedupe_key)
            return False

    def send_test(self) -> tuple[bool, str]:
        """Deliver a test message on this thread so the button can report the result."""
        try:
            risk = self.settings.all_risk_settings()
        except Exception:
            logger.exception("Could not read alert settings")
            return False, "Could not read alert settings."
        if not risk.get("telegram_alerts_enabled"):
            return False, "Turn on Telegram alerts and save, then try again."
        token = str(risk.get("telegram_bot_token") or "").strip()
        chat_id = str(risk.get("telegram_alert_chat_id") or "").strip()
        if not token or not chat_id:
            return False, "Save a bot token and chat id first."
        from app.services.alert_format import format_test

        if self.deliver(token, chat_id, format_test(), attempts=2):
            return True, "Sent"
        return False, self.last_error or "Telegram did not accept the test alert."

    def deliver(self, token: str, chat_id: str, message: str, attempts: int = MAX_ATTEMPTS) -> bool:
        delay = 1.0
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": message}).encode()
        for attempt in range(1, attempts + 1):
            try:
                response = self._opener(url, data=data, timeout=8)
                try:
                    response.read()
                finally:
                    close = getattr(response, "close", None)
                    if close:
                        close()
                self.last_error = ""
                return True
            except urllib.error.HTTPError as exc:
                retry_after = _retry_after(exc)
                self.last_error = f"HTTP {exc.code}"
                if exc.code == 429 or 500 <= exc.code < 600:
                    logger.warning(
                        "Telegram send HTTP %s (attempt %s/%s)",
                        exc.code,
                        attempt,
                        attempts,
                    )
                    if attempt >= attempts:
                        break
                    self._sleep(retry_after if retry_after is not None else delay)
                    delay = min(delay * 2, 30)
                    continue
                logger.error("Telegram send failed: HTTP %s", exc.code)
                return False
            except Exception as exc:
                self.last_error = "network error"
                logger.warning(
                    "Telegram send error (attempt %s/%s): %s",
                    attempt,
                    attempts,
                    type(exc).__name__,
                )
                if attempt >= attempts:
                    break
                self._sleep(delay)
                delay = min(delay * 2, 30)
        logger.error("Telegram send gave up after %s attempts", attempts)
        return False

    def shutdown(self, timeout: float = 3.0) -> None:
        worker = self._worker
        if worker is None or not worker.is_alive():
            return
        try:
            self._queue.put(None, timeout=1)
        except queue.Full:
            logger.error("Telegram alert queue is full; shutdown message was not flushed")
            return
        worker.join(timeout)

    def _claim_dedupe(self, key: str) -> bool:
        now = self._clock()
        with self._dedupe_lock:
            last = self._dedupe.get(key)
            if last is not None and now - last < DEDUPE_WINDOW_SEC:
                return False
            self._dedupe[key] = now
            if len(self._dedupe) > 500:
                cutoff = now - DEDUPE_WINDOW_SEC
                self._dedupe = {item: seen for item, seen in self._dedupe.items() if seen >= cutoff}
            return True

    def _release_dedupe(self, key: str) -> None:
        with self._dedupe_lock:
            self._dedupe.pop(key, None)

    def _ensure_worker(self) -> None:
        if not self._allow_worker:
            return
        with self._worker_lock:
            if self._worker and self._worker.is_alive():
                return
            self._worker = threading.Thread(
                target=self._run,
                name="telegram-alerts",
                daemon=True,
            )
            self._worker.start()

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            batch = [item]
            deadline = self._clock() + BURST_WINDOW_SEC
            while len(batch) < MAX_BURST and self._clock() < deadline:
                try:
                    nxt = self._queue.get_nowait()
                except queue.Empty:
                    self._sleep(0.05)
                    continue
                if nxt is None:
                    self._send_batch(batch)
                    return
                batch.append(nxt)
            self._send_batch(batch)

    def _send_batch(self, batch: list[tuple[str, str, str]]) -> None:
        grouped: list[tuple[str, str, list[str]]] = []
        for token, chat_id, text in batch:
            if grouped and grouped[-1][0] == token and grouped[-1][1] == chat_id:
                grouped[-1][2].append(text)
            else:
                grouped.append((token, chat_id, [text]))
        for token, chat_id, parts in grouped:
            for text in _chunks_within(parts, 4000):
                self._pace()
                self.deliver(token, chat_id, text)
                self._last_sent = self._clock()

    def _pace(self) -> None:
        if self._last_sent <= 0:
            return
        wait = MIN_SEND_INTERVAL_SEC - (self._clock() - self._last_sent)
        if wait > 0:
            self._sleep(wait)


def _chunks_within(parts: list[str], limit: int) -> list[str]:
    """Join short alerts, but never glue them into a message Telegram would reject."""
    chunks: list[str] = []
    bucket: list[str] = []
    size = 0
    for part in parts:
        text = part if len(part) <= limit else part[: limit - 1] + "…"
        extra = len(text) + (2 if bucket else 0)
        if bucket and size + extra > limit:
            chunks.append("\n\n".join(bucket))
            bucket = [text]
            size = len(text)
        else:
            bucket.append(text)
            size += extra
    if bucket:
        chunks.append("\n\n".join(bucket))
    return chunks


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    headers = getattr(exc, "headers", None)
    if not headers:
        return None
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return None
