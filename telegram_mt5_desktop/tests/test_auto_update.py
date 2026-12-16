import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.services.auto_update import (
    AutoUpdateController,
    seconds_remaining,
    should_auto_install,
)
from app.services.updater import (
    create_program_backup,
    preflight_incoming,
    should_backup,
    should_keep_local,
    versions_differ,
)
from update_health_watchdog import decide_rollback, restore_backup


class VersionCompareTests(unittest.TestCase):
    def test_versions_differ(self):
        self.assertFalse(versions_differ("0.5.2", "0.5.2"))
        self.assertTrue(versions_differ("0.5.2", "0.5.3"))
        self.assertFalse(versions_differ("0.5.2", ""))
        self.assertTrue(versions_differ("", "0.5.3"))


class CountdownTests(unittest.TestCase):
    def test_seconds_remaining(self):
        self.assertEqual(seconds_remaining(100, 40), 60)
        self.assertEqual(seconds_remaining(100, 150), 0)

    def test_should_auto_install(self):
        self.assertFalse(should_auto_install(False, 100, 200, False))
        self.assertFalse(should_auto_install(True, 100, 50, False))
        self.assertTrue(should_auto_install(True, 100, 100, False))
        self.assertTrue(should_auto_install(True, 100, 200, False))
        self.assertFalse(should_auto_install(True, 100, 200, True))

    def test_controller_starts_countdown_and_expires(self):
        clock = {"now": 1_000.0}

        def now():
            return clock["now"]

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "VERSION").write_text("0.5.2", encoding="utf-8")
            controller = AutoUpdateController(
                base,
                check_interval=30,
                countdown_seconds=300,
                now_fn=now,
            )

            with mock.patch.object(controller, "enabled", return_value=True), mock.patch(
                "app.services.updater.check_for_update",
                return_value={
                    "current": "0.5.2",
                    "latest": "0.5.3",
                    "update_available": True,
                    "changes": [{"version": "0.5.3", "notes": ["notes"]}],
                    "error": "",
                },
            ), mock.patch.object(controller, "_set_postponed_version"), mock.patch.object(
                controller, "_postponed_version", return_value=""
            ), mock.patch.object(controller, "_notify_pending_locked"):
                status = controller.tick()
                self.assertTrue(status["pending"])
                self.assertEqual(status["target_version"], "0.5.3")
                self.assertEqual(status["seconds_remaining"], 300)

                clock["now"] = 1_000.0 + 299
                status = controller.tick()
                self.assertTrue(status["pending"])
                self.assertFalse(status["applying"])

                with mock.patch.object(controller, "_begin_apply_locked", return_value={"applying": True}) as apply:
                    clock["now"] = 1_000.0 + 300
                    controller.tick()
                    apply.assert_called_once()

    def test_postpone_clears_pending_until_next_check(self):
        clock = {"now": 5_000.0}

        def now():
            return clock["now"]

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            controller = AutoUpdateController(
                base,
                check_interval=1_800,
                countdown_seconds=300,
                now_fn=now,
            )
            controller._pending_version = "0.5.3"
            controller._pending_deadline = 5_300.0
            postponed = {}

            with mock.patch.object(
                controller,
                "_set_postponed_version",
                side_effect=lambda v: postponed.update(version=v),
            ), mock.patch.object(
                controller,
                "_postponed_version",
                side_effect=lambda: postponed.get("version", ""),
            ):
                status = controller.postpone("not now")
                self.assertFalse(status["pending"])
                self.assertEqual(postponed.get("version"), "0.5.3")

                # Still inside the check interval — no new countdown.
                clock["now"] = 5_100.0
                with mock.patch.object(controller, "enabled", return_value=True), mock.patch(
                    "app.services.updater.check_for_update"
                ) as check:
                    controller._last_check_at = 5_000.0
                    controller._started = True
                    status = controller.tick()
                    check.assert_not_called()
                    self.assertFalse(status["pending"])

    def test_disabled_during_countdown_postpones(self):
        clock = {"now": 1_000.0}

        def now():
            return clock["now"]

        with tempfile.TemporaryDirectory() as tmp:
            controller = AutoUpdateController(
                Path(tmp),
                check_interval=1_800,
                countdown_seconds=300,
                now_fn=now,
            )
            controller._pending_version = "0.5.5"
            controller._pending_deadline = 1_200.0
            with mock.patch.object(controller, "enabled", return_value=False), mock.patch.object(
                controller, "_set_postponed_version"
            ), mock.patch.object(controller, "_postponed_version", return_value=""):
                status = controller.tick()
                self.assertFalse(status["pending"])

    def test_transient_failure_retries_sooner(self):
        from app.services.auto_update import _is_transient_update_failure

        self.assertTrue(
            _is_transient_update_failure(
                "Update postponed: an MT5 order is still in progress. Try again in a moment."
            )
        )
        self.assertFalse(_is_transient_update_failure("Pre-flight import failed"))


class PreflightAndBackupTests(unittest.TestCase):
    def test_backup_skips_secrets_and_data(self):
        self.assertFalse(should_backup(Path(".env")))
        self.assertFalse(should_backup(Path("data") / "copier.sqlite3"))
        self.assertFalse(should_backup(Path(".venv") / "lib" / "x.py"))
        self.assertTrue(should_backup(Path("server") / "main.py"))
        self.assertTrue(should_keep_local(Path("telegram_mt5_copier.session")))

    def test_create_program_backup_copies_code_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "server").mkdir()
            (base / "server" / "main.py").write_text("ok", encoding="utf-8")
            (base / ".env").write_text("SECRET=1", encoding="utf-8")
            (base / "data").mkdir()
            (base / "data" / "copier.sqlite3").write_text("db", encoding="utf-8")
            backup = create_program_backup(base)
            self.assertTrue((backup / "server" / "main.py").exists())
            self.assertFalse((backup / ".env").exists())
            self.assertFalse((backup / "data" / "copier.sqlite3").exists())

    def test_preflight_failure_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            incoming = Path(tmp)
            (incoming / "server").mkdir()
            (incoming / "server" / "main.py").write_text("raise SystemExit('boom')\n", encoding="utf-8")
            ok, detail = preflight_incoming(Path("python3"), incoming, timeout=20)
            self.assertFalse(ok)
            self.assertTrue(detail)

    def test_preflight_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            incoming = Path(tmp)
            (incoming / "server").mkdir()
            (incoming / "server" / "__init__.py").write_text("", encoding="utf-8")
            (incoming / "server" / "main.py").write_text("APP = 1\n", encoding="utf-8")
            ok, detail = preflight_incoming(Path("python3"), incoming, timeout=20)
            self.assertTrue(ok, detail)
            self.assertEqual(detail, "")


class RollbackDecisionTests(unittest.TestCase):
    def test_decide_rollback(self):
        self.assertTrue(decide_rollback(False))
        self.assertFalse(decide_rollback(True))

    def test_restore_backup_writes_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "install"
            backup = root / "backup"
            (backup / "app").mkdir(parents=True)
            (backup / "app" / "x.py").write_text("old", encoding="utf-8")
            (base / "app").mkdir(parents=True)
            (base / "app" / "x.py").write_text("broken", encoding="utf-8")
            restore_backup(base, backup)
            self.assertEqual((base / "app" / "x.py").read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
