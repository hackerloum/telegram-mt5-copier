"""Background auto-update: periodic check, 5-minute countdown, postpone.

The countdown and install run in the FastAPI process, so they continue while
the desktop window is closed to the tray.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

logger = logging.getLogger("telegram_mt5_copier.auto_update")

CHECK_INTERVAL_SECONDS = 30 * 60
COUNTDOWN_SECONDS = 5 * 60
# After a transient failure (MT5 busy, brief lock), retry sooner than a full
# 5-minute countdown so the update still lands without looking "stuck".
RETRY_AFTER_FAILURE_SECONDS = 60
SETTING_ENABLED = "auto_update_enabled"
SETTING_POSTPONED = "auto_update_postponed_version"


class AutoUpdateController:
    """Thread-safe countdown + scheduling for automatic installs."""

    def __init__(
        self,
        base_dir: Path,
        *,
        check_interval: float = CHECK_INTERVAL_SECONDS,
        countdown_seconds: float = COUNTDOWN_SECONDS,
        retry_after_failure: float = RETRY_AFTER_FAILURE_SECONDS,
        now_fn=None,
    ):
        self.base_dir = Path(base_dir)
        self.check_interval = float(check_interval)
        self.countdown_seconds = float(countdown_seconds)
        self.retry_after_failure = float(retry_after_failure)
        self._now = now_fn or time.time
        self._lock = threading.RLock()
        self._last_check_at = 0.0
        self._pending_version = ""
        self._pending_deadline = 0.0
        self._pending_changes: list[dict] = []
        self._pending_current = ""
        self._applying = False
        self._last_error = ""
        self._alerted_version = ""
        self._started = False
        self._failure_streak = 0

    def enabled(self) -> bool:
        try:
            from server.deps import settings as svc

            return bool(svc.get_bool(SETTING_ENABLED, True))
        except Exception:
            return True

    def set_enabled(self, value: bool) -> None:
        from server.deps import database

        database.set_setting(SETTING_ENABLED, "true" if value else "false")
        if not value:
            self.postpone("auto-update turned off")

    def _postponed_version(self) -> str:
        try:
            from server.deps import database

            return (database.get_setting(SETTING_POSTPONED) or "").strip()
        except Exception:
            return ""

    def _set_postponed_version(self, version: str) -> None:
        from server.deps import database

        database.set_setting(SETTING_POSTPONED, (version or "").strip())

    def status(self) -> dict:
        with self._lock:
            now = self._now()
            remaining = max(0, int(self._pending_deadline - now)) if self._pending_version else 0
            return {
                "auto_update_enabled": self.enabled(),
                "pending": bool(self._pending_version) and not self._applying,
                "applying": self._applying,
                "target_version": self._pending_version,
                "current": self._pending_current,
                "deadline_ts": self._pending_deadline,
                "seconds_remaining": remaining,
                "changes": list(self._pending_changes),
                "postponed_version": self._postponed_version(),
                "last_check_at": self._last_check_at,
                "check_interval_seconds": int(self.check_interval),
                "countdown_seconds": int(self.countdown_seconds),
                "error": self._last_error,
                "failure_streak": self._failure_streak,
            }

    def tick(self) -> dict:
        """Run from the backend loop: maybe check, maybe auto-install."""
        with self._lock:
            if self._applying:
                return self.status()
            if self._pending_version:
                if not self.enabled():
                    return self.postpone("auto-update turned off")
                if self._now() >= self._pending_deadline:
                    return self._begin_apply_locked(reason="countdown finished")
                return self.status()
            if not self.enabled():
                return self.status()
            due = (self._now() - self._last_check_at) >= self.check_interval
            if not self._started:
                self._started = True
                due = True
            if due:
                self._run_check_locked(clear_postpone=True)
            return self.status()

    def force_check(self) -> dict:
        with self._lock:
            # Manual "Check for update" should arm the countdown when auto is on,
            # even if the user said Not now earlier in this cycle.
            self._run_check_locked(clear_postpone=True)
            return self.status()

    def postpone(self, reason: str = "not now") -> dict:
        """Dismiss until the next periodic check (default 30 minutes)."""
        with self._lock:
            version = self._pending_version
            if version:
                self._set_postponed_version(version)
            self._clear_pending_locked()
            self._last_error = ""
            self._failure_streak = 0
            logger.info("Auto-update postponed (%s) for %s until next check", reason, version or "none")
            return self.status()

    def apply_now(self) -> dict:
        with self._lock:
            return self._begin_apply_locked(reason="user requested")

    def _run_check_locked(self, *, clear_postpone: bool) -> None:
        from app.services.updater import check_for_update

        self._last_check_at = self._now()
        postponed = self._postponed_version()
        if clear_postpone and postponed:
            # A new check cycle: offer again even if they said Not now last time.
            self._set_postponed_version("")
            postponed = ""
        try:
            info = check_for_update(self.base_dir)
        except Exception as exc:
            self._last_error = str(exc)
            logger.exception("Auto-update check failed")
            self._alert_failure(f"Update check failed: {exc}")
            return
        self._last_error = str(info.get("error") or "")
        if self._last_error and not info.get("update_available"):
            logger.warning("Update check error: %s", self._last_error)
        if not info.get("update_available"):
            self._clear_pending_locked()
            return
        latest = str(info.get("latest") or "").strip()
        if not latest:
            return
        if postponed and postponed == latest and not clear_postpone:
            # Manual check while postponed: show availability via API but do not
            # restart the countdown until the next periodic cycle.
            return
        if self._pending_version == latest and self._pending_deadline > self._now():
            return
        self._pending_version = latest
        self._pending_current = str(info.get("current") or "")
        self._pending_changes = list(info.get("changes") or [])
        self._pending_deadline = self._now() + self.countdown_seconds
        self._failure_streak = 0
        self._set_postponed_version("")
        self._notify_pending_locked()
        logger.info(
            "Auto-update armed: %s -> %s in %.0fs",
            self._pending_current,
            latest,
            self.countdown_seconds,
        )

    def _notify_pending_locked(self) -> None:
        if self._alerted_version == self._pending_version:
            return
        self._alerted_version = self._pending_version
        try:
            from app.services.alerts import update_available as alert_update

            minutes = max(1, int(self.countdown_seconds // 60))
            alert_update(
                current=self._pending_current,
                latest=self._pending_version,
                changes=self._pending_changes,
                minutes=minutes,
            )
        except Exception:
            logger.exception("Could not send update-available alert")

    def _clear_pending_locked(self) -> None:
        self._pending_version = ""
        self._pending_deadline = 0.0
        self._pending_changes = []
        self._pending_current = ""

    def _begin_apply_locked(self, *, reason: str) -> dict:
        if self._applying:
            return self.status()
        if not self.enabled() and reason == "countdown finished":
            return self.postpone("auto-update turned off")
        target = self._pending_version
        self._applying = True
        self._last_error = ""
        logger.info("Auto-update applying (%s) -> %s", reason, target or "latest")
        try:
            from app.services.alerts import update_installing

            update_installing(target or "latest")
        except Exception:
            logger.exception("Could not send update-installing alert")

        def _run() -> None:
            try:
                from app.services.updater import apply_update, restart_process_soon
                from server.deps import database

                result = apply_update(self.base_dir)
                if not result.get("ok"):
                    message = str(result.get("message") or "Update failed")
                    transient = _is_transient_update_failure(message)
                    with self._lock:
                        self._applying = False
                        self._last_error = message
                        self._failure_streak += 1
                        # Keep offering; retry sooner on transient failures so
                        # a busy MT5 queue does not look like a dead countdown.
                        if self._pending_version:
                            delay = (
                                self.retry_after_failure
                                if transient
                                else self.countdown_seconds
                            )
                            self._pending_deadline = self._now() + delay
                    logger.error(
                        "Auto-update apply failed (streak=%s, retry_in=%.0fs): %s",
                        self._failure_streak,
                        self.retry_after_failure if transient else self.countdown_seconds,
                        message,
                    )
                    try:
                        database.log_error("auto_update", message)
                    except Exception:
                        pass
                    self._alert_failure(message)
                    return
                try:
                    database.set_setting("copier_autostart", "true")
                except Exception:
                    pass
                try:
                    from app.services.alerts import app_stopped

                    app_stopped()
                except Exception:
                    pass
                restart_process_soon(self.base_dir)
            except Exception as exc:
                logger.exception("Auto-update apply crashed")
                with self._lock:
                    self._applying = False
                    self._last_error = str(exc)
                    self._failure_streak += 1
                    if self._pending_version:
                        self._pending_deadline = self._now() + self.retry_after_failure
                self._alert_failure(f"Update crashed: {exc}")

        threading.Thread(target=_run, name="auto-update-apply", daemon=True).start()
        return self.status()

    def _alert_failure(self, message: str) -> None:
        try:
            from app.services.alerts import update_failed

            update_failed(message)
        except Exception:
            logger.exception("Could not send update-failed alert")


def _is_transient_update_failure(message: str) -> bool:
    text = (message or "").lower()
    return any(
        marker in text
        for marker in (
            "mt5 order is still in progress",
            "postponed",
            "try again",
            "busy",
            "locked",
            "being used by another process",
            "permission denied",
            "winerror 32",
            "winerror 5",
        )
    )


_controller: AutoUpdateController | None = None
_controller_lock = threading.Lock()


def get_controller(base_dir: Path | None = None) -> AutoUpdateController:
    global _controller
    with _controller_lock:
        if _controller is None:
            if base_dir is None:
                from server.deps import BASE_DIR

                base_dir = BASE_DIR
            _controller = AutoUpdateController(base_dir)
        return _controller


def seconds_remaining(deadline_ts: float, now: float) -> int:
    """Pure helper for tests."""
    return max(0, int(deadline_ts - now))


def should_auto_install(pending: bool, deadline_ts: float, now: float, applying: bool) -> bool:
    """Pure helper for tests."""
    if applying or not pending:
        return False
    return now >= deadline_ts
