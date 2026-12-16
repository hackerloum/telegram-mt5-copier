"""Long-poll the alert bot for /status, /positions, /pause, /resume, and /help."""

from __future__ import annotations

import json
import logging
import threading
import urllib.parse
import urllib.request

from app.services.bot_commands import handle_update

logger = logging.getLogger("telegram_mt5_copier.alerts")


class BotPoller:
    def __init__(self, settings, actions, sender, opener=None):
        self.settings = settings
        self.actions = actions
        self.sender = sender
        self._opener = opener or urllib.request.urlopen
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="telegram-commands", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=0.5)

    def _run(self) -> None:
        offset = None
        primed = False
        while not self._stop.is_set():
            risk = self.settings.all_risk_settings()
            token = str(risk.get("telegram_bot_token") or "").strip()
            chat_id = str(risk.get("telegram_alert_chat_id") or "").strip()
            if not risk.get("telegram_alerts_enabled") or not token or not chat_id:
                primed = False
                offset = None
                if self._stop.wait(5):
                    return
                continue
            timeout = 0 if not primed else 20
            try:
                updates = self._get_updates(token, offset, timeout)
            except Exception as exc:
                logger.warning("Bot command poll failed: %s", type(exc).__name__)
                if self._stop.wait(5):
                    return
                continue
            if not primed:
                if updates:
                    offset = int(updates[-1]["update_id"]) + 1
                primed = True
                continue
            for update in updates:
                try:
                    offset = int(update["update_id"]) + 1
                except (KeyError, TypeError, ValueError):
                    continue
                try:
                    reply = handle_update(update, chat_id, self.actions)
                except Exception:
                    logger.exception("Bot command failed")
                    continue
                if reply:
                    parts = reply if isinstance(reply, (list, tuple)) else [reply]
                    for part in parts:
                        if part:
                            self.sender.send(str(part))

    def _get_updates(self, token: str, offset, timeout: int) -> list[dict]:
        params = {"timeout": timeout, "allowed_updates": json.dumps(["message"])}
        if offset is not None:
            params["offset"] = offset
        query = urllib.parse.urlencode(params)
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/getUpdates?{query}",
            headers={"User-Agent": "tg-mt5-copier"},
        )
        response = self._opener(request, timeout=timeout + 5)
        try:
            payload = json.loads(response.read().decode("utf-8"))
        finally:
            close = getattr(response, "close", None)
            if close:
                close()
        if not payload.get("ok"):
            raise RuntimeError("getUpdates was rejected")
        return list(payload.get("result") or [])
