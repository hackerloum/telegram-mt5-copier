"""Exercise the real Uvicorn startup order, without Telegram or MT5 connections."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from server import relaunch


def test_watchdog_gets_first_chance(monkeypatch):
    sleeps = []
    probes = iter([True, False] + [False] * 9 + [True])
    monkeypatch.setattr(relaunch, "_listening", lambda: next(probes))
    monkeypatch.setattr(relaunch.time, "sleep", sleeps.append)
    monkeypatch.setattr(relaunch.subprocess, "Popen", lambda **kw: pytest.fail("duplicate launch"))
    assert relaunch.main() == 0
    assert sum(sleeps) >= 5


def test_standalone_fallback_still_starts_once(monkeypatch):
    sleeps, children = [], []
    monkeypatch.setattr(relaunch, "_listening", lambda: False)
    monkeypatch.setattr(relaunch.time, "sleep", sleeps.append)
    monkeypatch.setattr(relaunch.subprocess, "Popen", lambda **kw: children.append(kw))
    assert relaunch.main() == 0
    assert sum(sleeps) >= 15
    child, = children
    assert "server.main:app" in child["args"]


def test_real_uvicorn_bind_failure_and_normal_shutdown(tmp_path):
    # Use a separate database and process. Uvicorn exits with SystemExit on bind failure.
    code = """
import asyncio
import socket
import uvicorn
from server import main
from app.services import alerts

events = []
alerts.app_started = lambda *a, **kw: events.append("started")
alerts.app_stopped = lambda: events.append("stopped")
alerts.start_command_bot = lambda: events.append("polling")
alerts.stop_command_bot = lambda: events.append("poller stopped")

async def idle():
    await asyncio.Event().wait()

main._pending_loop = main._automation_loop = main._watchdog_loop = idle
main._resume_copier = main._auto_update_loop = idle

with socket.socket() as busy:
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    try:
        uvicorn.run(main.app, host="127.0.0.1", port=busy.getsockname()[1], log_level="error")
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("duplicate server should fail to bind")
    assert events == [], events

async def normal():
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="error"))
    task = asyncio.create_task(server.serve())
    try:
        for _ in range(80):
            if "polling" in events:
                break
            await asyncio.sleep(0.05)
        assert server.started
        assert events == ["started", "polling"], events
    finally:
        server.should_exit = True
        await task
    assert events == ["started", "polling", "poller stopped", "stopped"], events

asyncio.run(normal())
"""
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "COPIER_BASE_DIR": str(tmp_path)},
        capture_output=True, text=True, timeout=25,
    )
    assert result.returncode == 0, result.stderr
