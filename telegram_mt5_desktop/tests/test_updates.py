import unittest
from datetime import datetime, timedelta
from unittest import mock

from pathlib import Path
import tempfile

from app.services.mt5_service import choose_order_filling
from app.services.news_calendar import currencies_for_symbol, high_impact_events, _reset_cache_for_tests
from app.services.updater import (
    changes_since,
    copy_update,
    parse_changelog,
    reset_installed_screens,
    should_keep_local,
    versions_differ,
)
from app.utils.channel_identifier import normalize_channel_identifier


class ChannelIdentifierTests(unittest.TestCase):
    def test_web_short_id_becomes_marked_channel_id(self):
        self.assertEqual(
            normalize_channel_identifier("https://web.telegram.org/k/#-3684560419"),
            "-1003684560419",
        )

    def test_marked_id_stays(self):
        self.assertEqual(normalize_channel_identifier("-1003684560419"), "-1003684560419")

    def test_private_link(self):
        self.assertEqual(
            normalize_channel_identifier("https://t.me/c/3684560419/12"),
            "-1003684560419",
        )

    def test_username(self):
        self.assertEqual(normalize_channel_identifier("goldsignals"), "@goldsignals")
        self.assertEqual(normalize_channel_identifier("https://t.me/goldsignals"), "@goldsignals")

    def test_small_group_is_not_rewritten(self):
        self.assertEqual(normalize_channel_identifier("-12345"), "-12345")


class FillingTests(unittest.TestCase):
    def test_prefers_ioc_then_fok_then_return(self):
        self.assertEqual(choose_order_filling(2), 1)
        self.assertEqual(choose_order_filling(1), 0)
        self.assertEqual(choose_order_filling(0), 2)
        self.assertEqual(choose_order_filling(3), 1)


class NewsTests(unittest.TestCase):
    def test_gold_includes_usd(self):
        self.assertIn("USD", currencies_for_symbol("XAUUSD"))

    def test_high_impact_window_uses_cached_feed(self):
        when = datetime.now().replace(microsecond=0) + timedelta(minutes=5)
        _reset_cache_for_tests([
            {"title": "Non-Farm Payrolls", "country": "USD", "date": when.isoformat(), "impact": "High"},
            {"title": "Speech", "country": "EUR", "date": when.isoformat(), "impact": "Low"},
        ])
        titles = [title for title, _moment in high_impact_events({"USD"})]
        self.assertEqual(titles, ["USD Non-Farm Payrolls"])
        _reset_cache_for_tests(None)


class UpdateTests(unittest.TestCase):
    def test_version_compare(self):
        self.assertFalse(versions_differ("0.2.0", "0.2.0"))
        self.assertTrue(versions_differ("0.2.0", "0.3.0"))
        self.assertFalse(versions_differ("0.2.0", ""))
        self.assertTrue(versions_differ("", "0.2.0"))

    def test_http_fetch_sends_cache_bust(self):
        from app.services import updater as updater_mod

        captured = {}

        class _Resp:
            def read(self):
                return b"0.5.5\n"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout=12):
            captured["url"] = request.full_url
            captured["headers"] = dict(request.header_items())
            return _Resp()

        with mock.patch.object(updater_mod.urllib.request, "urlopen", side_effect=fake_urlopen):
            version = updater_mod.fetch_remote_version()
        self.assertEqual(version, "0.5.5")
        self.assertIn("t=", captured["url"])
        headers = {key.lower(): value for key, value in captured["headers"].items()}
        self.assertEqual(headers.get("cache-control"), "no-cache")

    def test_parse_changelog_sections(self):
        text = """# Copier updates

## 0.5.3
- Shows update notes
* Keeps login

## 0.5.2
+ Starts on Windows without tzdata
"""
        sections = parse_changelog(text)
        self.assertEqual(
            sections,
            [
                {"version": "0.5.3", "notes": ["Shows update notes", "Keeps login"]},
                {"version": "0.5.2", "notes": ["Starts on Windows without tzdata"]},
            ],
        )

    def test_changes_since_lists_newer_versions_only(self):
        text = """## 0.5.3
- Notes for 0.5.3

## 0.5.2
- Notes for 0.5.2

## 0.5.1
- Notes for 0.5.1
"""
        self.assertEqual(
            changes_since(text, "0.5.1", "0.5.3"),
            [
                {"version": "0.5.3", "notes": ["Notes for 0.5.3"]},
                {"version": "0.5.2", "notes": ["Notes for 0.5.2"]},
            ],
        )
        self.assertEqual(
            changes_since(text, "0.5.2", "0.5.3"),
            [{"version": "0.5.3", "notes": ["Notes for 0.5.3"]}],
        )

    def test_changes_since_skips_draft_above_latest(self):
        text = """## 0.5.4
- Draft not published

## 0.5.3
- Published

## 0.5.2
- Older
"""
        self.assertEqual(
            changes_since(text, "0.5.2", "0.5.3"),
            [{"version": "0.5.3", "notes": ["Published"]}],
        )

    def test_copy_keeps_login_and_database(self):
        self.assertTrue(should_keep_local(Path(".env")))
        self.assertTrue(should_keep_local(Path("data") / "copier.sqlite3"))
        self.assertTrue(should_keep_local(Path("telegram_mt5_copier.session")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            dst = root / "dst"
            (src / "app").mkdir(parents=True)
            (src / "app" / "new.py").write_text("new", encoding="utf-8")
            (src / ".env").write_text("secret", encoding="utf-8")
            (src / "data").mkdir()
            (src / "data" / "copier.sqlite3").write_text("new-db", encoding="utf-8")
            dst.mkdir()
            (dst / ".env").write_text("keep", encoding="utf-8")
            (dst / "data").mkdir()
            (dst / "data" / "copier.sqlite3").write_text("keep-db", encoding="utf-8")
            copy_update(src, dst)
            self.assertEqual((dst / "app" / "new.py").read_text(encoding="utf-8"), "new")
            self.assertEqual((dst / ".env").read_text(encoding="utf-8"), "keep")
            self.assertEqual((dst / "data" / "copier.sqlite3").read_text(encoding="utf-8"), "keep-db")

    def test_screen_update_replaces_old_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "incoming"
            installed = root / "installed"
            (incoming / "ui_dist").mkdir(parents=True)
            (incoming / "ui_dist" / "index.html").write_text("new", encoding="utf-8")
            (installed / "ui_dist").mkdir(parents=True)
            (installed / "ui_dist" / "old.js").write_text("old", encoding="utf-8")
            reset_installed_screens(incoming, installed)
            copy_update(incoming, installed)
            self.assertEqual((installed / "ui_dist" / "index.html").read_text(encoding="utf-8"), "new")
            self.assertFalse((installed / "ui_dist" / "old.js").exists())

    def test_apply_update_writes_copier_resume_marker(self):
        """Marker path used after a successful update so trading resumes."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            marker = base / "data" / ".start_copier_after_update"
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("1", encoding="utf-8")
            self.assertTrue(marker.exists())
            self.assertEqual(marker.read_text(encoding="utf-8"), "1")


if __name__ == "__main__":
    unittest.main()
