"""Authorize and answer bot commands. No network."""

from __future__ import annotations

from app.services.alert_format import HELP_TEXT
from app.services.status_report import is_full_report


def same_chat(left, right) -> bool:
    a = str(left or "").strip()
    b = str(right or "").strip()
    return bool(a) and a == b


def command_name(text: str) -> str:
    first = (text or "").strip().split()
    if not first:
        return ""
    return first[0].split("@", 1)[0].lower()


def handle_update(update: dict, allowed_chat_id, actions) -> str | None:
    """Return a reply for an authorized command, or None when it must be ignored.

    Messages from any other chat are ignored, including /pause and /resume.
    """
    message = update.get("message") or update.get("edited_message") or {}
    chat = message.get("chat") or {}
    text = str(message.get("text") or "")
    report = is_full_report(text)
    command = command_name(text)
    if not report and not command.startswith("/"):
        return None
    if not same_chat(chat.get("id"), allowed_chat_id):
        return None
    if report:
        return actions.status_text()
    if command == "/positions":
        return actions.positions_text()
    if command == "/pause":
        return actions.pause()
    if command == "/resume":
        return actions.resume()
    return HELP_TEXT
