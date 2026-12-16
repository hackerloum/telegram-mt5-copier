import asyncio
from datetime import datetime, timedelta, timezone
import inspect
import threading
import time
from typing import Callable

from app.services.scalp import parse_heads_up
from app.utils.channel_identifier import normalize_channel_identifier

try:
    from telethon import TelegramClient, events
    from telethon import utils as telethon_utils
except ImportError:  # pragma: no cover - depends on local install
    TelegramClient = None
    events = None
    telethon_utils = None


def stale_heads_up(message):
    if not parse_heads_up(message.raw_text or ""):
        return False
    return not message.date or datetime.now(timezone.utc) - message.date > timedelta(seconds=30)


class TelegramService:
    def __init__(self, api_id, api_hash, session_name: str, database):
        self.api_id = api_id
        self.api_hash = api_hash
        self.session_name = session_name
        self.database = database
        self.client = None
        self.loop = None
        self.thread = None
        self.running = False
        self.ready = False
        self.last_error = ""
        self.startup_message = ""
        self.seen_message_keys: set[tuple[int, int]] = set()
        self.reload_requested = False
        # Optional proxy settings (set by the app before connecting)
        self.proxy_settings: dict | None = None

    def apply_credentials(self, api_id, api_hash, session_name: str) -> None:
        changed = (
            self.api_id != api_id
            or self.api_hash != api_hash
            or self.session_name != session_name
        )
        self.api_id = api_id
        self.api_hash = api_hash
        self.session_name = session_name
        if changed and not self.running:
            self.client = None

    def _build_client(self):
        """
        Create a TelegramClient, applying a proxy if one is configured.
        Supports SOCKS5 and MTProto proxies (for use on networks that
        block Telegram via DPI).
        """
        if TelegramClient is None:
            raise RuntimeError("Telethon package is not installed")

        proxy = self.proxy_settings or {}
        if proxy.get("enabled") and proxy.get("host") and proxy.get("port"):
            ptype = str(proxy.get("type", "socks5")).lower()
            host = proxy["host"]
            port = int(proxy["port"])

            if ptype == "mtproto":
                # MTProto proxy: (host, port, secret)
                from telethon.network import ConnectionTcpMTProxyRandomizedIntermediate
                secret = proxy.get("secret", "")
                return TelegramClient(
                    self.session_name, self.api_id, self.api_hash,
                    connection=ConnectionTcpMTProxyRandomizedIntermediate,
                    proxy=(host, port, secret),
                )
            else:
                # SOCKS5 proxy via python-socks
                import socks  # provided by python-socks
                user = proxy.get("user") or None
                pwd = proxy.get("password") or None
                if user and pwd:
                    proxy_tuple = (socks.SOCKS5, host, port, True, user, pwd)
                else:
                    proxy_tuple = (socks.SOCKS5, host, port)
                return TelegramClient(
                    self.session_name, self.api_id, self.api_hash,
                    proxy=proxy_tuple,
                )

        # No proxy
        return TelegramClient(self.session_name, self.api_id, self.api_hash)

    async def _disconnect_client(self):
        if not self.client:
            return
        result = self.client.disconnect()
        if inspect.isawaitable(result):
            await result

    def has_credentials(self) -> bool:
        return bool(self.api_id and self.api_hash)

    async def _connect(self):
        if TelegramClient is None:
            raise RuntimeError("Telethon package is not installed")
        if not self.has_credentials():
            raise RuntimeError("Telegram API ID and API hash are required in .env")
        self.client = self._build_client()
        await self.client.start()
        return await self.client.is_user_authorized()

    def test_connection(self) -> tuple[bool, str]:
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            authorized = loop.run_until_complete(self._connect())
            loop.run_until_complete(self._disconnect_client())
            loop.close()
            return authorized, "Telegram connected"
        except Exception as exc:
            self.last_error = str(exc)
            return False, str(exc)

    def fetch_recent_messages(self, channel: str, limit: int = 25) -> list[dict]:
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(self._fetch_recent_messages(channel, limit))
        except Exception as exc:
            self.last_error = str(exc)
            self.database.log_error("telegram_replay", str(exc))
            return []
        finally:
            try:
                loop.close()
            except Exception:
                pass

    async def _fetch_recent_messages(self, channel: str, limit: int) -> list[dict]:
        await self._connect()
        try:
            entity = await self.client.get_entity(self._normalize_channel_identifier(channel))
            messages = await self.client.get_messages(entity, limit=limit)
            return [
                {"id": message.id, "text": message.raw_text or "", "date": str(message.date)}
                for message in messages
                if message and (message.raw_text or "").strip()
            ]
        finally:
            await self._disconnect_client()

    def start(self, message_callback: Callable[[str, str | None, int | None], None]) -> tuple[bool, str]:
        if self.running:
            if self.ready:
                return True, self.startup_message or "Telegram listener is running"
            return True, "Telegram is still connecting — give it a few seconds."
        if not self.has_credentials():
            return False, "Telegram API ID and API hash are required in .env"

        channels = [
            self._normalize_channel_identifier(row["identifier"])
            for row in self.database.list_channels(enabled_only=True)
        ]
        if not channels:
            return False, "Add and enable at least one Telegram channel"

        self.running = True
        self.ready = False
        self.reload_requested = False
        self.last_error = ""
        self.startup_message = "Starting Telegram listener"
        self.seen_message_keys = set()
        self.thread = threading.Thread(
            target=self._thread_main,
            args=(channels, message_callback),
            daemon=True,
        )
        self.thread.start()

        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if self.ready:
                return True, self.startup_message or "Telegram listener started"
            if not self.running:
                return False, self.last_error or "Telegram listener stopped during startup"
            time.sleep(0.1)

        # Still connecting (thread alive) — this is NOT a failure. The listener
        # keeps resolving in the background and goes live shortly.
        if self.running:
            return True, "Telegram is connecting (resolving channels) — it will be live shortly."
        return False, self.last_error or "Telegram listener failed to start"

    def stop(self) -> None:
        self.running = False
        self.ready = False
        if self.loop and self.client:
            asyncio.run_coroutine_threadsafe(self._disconnect_client(), self.loop)

    def _thread_main(self, channels, message_callback):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._listen(channels, message_callback))

    async def _listen(self, channels, message_callback):
        try:
            await self._connect()
            # Prime the entity cache BEFORE resolving channels. Telethon cannot
            # resolve a private channel by its numeric -100… ID unless it has
            # already cached that channel's access_hash. Loading the dialog list
            # once populates that cache for every chat the account is in,
            # including private VIP channels that have no public @username.
            await self._prime_dialogs()
            monitored = await self._resolve_channels(channels)
            if not monitored:
                raise RuntimeError(
                    "No enabled Telegram channels could be resolved. Check channel usernames and make sure your Telegram account has access."
                )
            names = ", ".join(sorted(monitored.values()))
            self.startup_message = f"Telegram listener watching {names}"
            self.ready = True

            @self.client.on(events.NewMessage())
            async def handler(event):
                peer_ids = await self._event_peer_ids(event)
                matched_id = next((peer_id for peer_id in peer_ids if peer_id in monitored), None)
                if matched_id is None:
                    return
                text = event.raw_text or ""
                if not text.strip() or stale_heads_up(event.message):
                    return
                self._dispatch_once(matched_id, event.message.id, text, monitored[matched_id], message_callback)

            @self.client.on(events.MessageEdited())
            async def edited_handler(event):
                peer_ids = await self._event_peer_ids(event)
                matched_id = next((peer_id for peer_id in peer_ids if peer_id in monitored), None)
                if matched_id is None:
                    return
                text = event.raw_text or ""
                if not text.strip() or stale_heads_up(event.message):
                    return
                message_callback(text, monitored[matched_id], event.message.id)

            catchup_since = datetime.now(timezone.utc) - timedelta(minutes=15)
            next_poll = 0.0
            reconnect_fails = 0
            while self.running:
                if self.reload_requested:
                    self.reload_requested = False
                    monitored = await self._refresh_monitored(monitored)
                if time.monotonic() >= next_poll:
                    # Self-heal: the connection can drop silently overnight while
                    # the thread stays alive (idle disconnect over a VPS/proxy).
                    # Detect it here (same event loop = safe) and reconnect. If
                    # we can't recover, exit so the watchdog restarts the whole
                    # listener (it checks `running`).
                    try:
                        if not self.client.is_connected():
                            self.database.log_error(
                                "telegram_reconnect",
                                "Connection dropped — reconnecting listener",
                            )
                            await asyncio.wait_for(self.client.connect(), timeout=20)

                        # ZOMBIE-SOCKET GUARD: is_connected() only checks the
                        # local transport, so a silently-severed VPS connection
                        # still reports True while every request hangs forever.
                        # Without a timeout the poll below would freeze this loop
                        # permanently — app says "connected" but is stone deaf.
                        # wait_for turns that hang into an error we can heal.
                        await asyncio.wait_for(
                            self._poll_recent_messages(
                                monitored, catchup_since, message_callback
                            ),
                            timeout=45,
                        )
                        reconnect_fails = 0
                    except Exception as exc:
                        reconnect_fails += 1
                        reason = (
                            "Poll stalled (zombie connection) — forcing full reconnect"
                            if isinstance(exc, asyncio.TimeoutError)
                            else str(exc)
                        )
                        self.database.log_error("telegram_reconnect", reason)
                        # A zombie socket must be torn down, not reused: a bare
                        # connect() on a half-dead client can hang again.
                        try:
                            await asyncio.wait_for(self._disconnect_client(), timeout=15)
                        except Exception:
                            pass
                        try:
                            await asyncio.wait_for(self.client.connect(), timeout=20)
                        except Exception as reconnect_exc:
                            self.database.log_error(
                                "telegram_reconnect", f"Reconnect failed: {reconnect_exc}"
                            )
                        if reconnect_fails >= 3:
                            self.last_error = f"Lost Telegram connection: {exc}"
                            break  # finally sets running=False -> watchdog revives
                        await asyncio.sleep(5)
                        continue

                    next_poll = time.monotonic() + 5
                await asyncio.sleep(0.5)
        except Exception as exc:
            self.last_error = str(exc)
            self.database.log_error("telegram_listener", str(exc))
        finally:
            self.ready = False
            await self._disconnect_client()
            self.running = False

    async def _prime_dialogs(self) -> None:
        """Load the account's dialog list so private channels (joined by numeric
        -100… ID with no public @username) get their access_hash cached.
        Without this, get_entity(-100…) raises 'Cannot find any entity' even
        when the account IS a member. Best-effort: a failure here must not
        block the listener from starting on its public channels."""
        try:
            await asyncio.wait_for(self.client.get_dialogs(limit=None), timeout=60)
        except Exception as exc:
            self.database.log_error(
                "telegram_dialogs", f"Could not prime dialog cache: {exc}"
            )

    async def _resolve_channels(self, channels: list[str]) -> dict[int, str]:
        # Resolve all channels CONCURRENTLY — serial resolution of many channels
        # over a proxy can take longer than the startup window and cause a false
        # "timeout". gather() resolves them in parallel (~time of the slowest).
        results = await asyncio.gather(
            *(self._resolve_one(identifier) for identifier in channels),
            return_exceptions=True,
        )
        monitored: dict[int, str] = {}
        for result in results:
            if isinstance(result, dict):
                monitored.update(result)
        return monitored

    async def _resolve_one(self, identifier: str) -> dict[int, str]:
        try:
            # A numeric identifier (private channel, e.g. -1002422665513) must be
            # looked up as an int; passing the string can fail to match the
            # cached entity.
            lookup = identifier
            stripped = identifier.lstrip("-")
            if stripped.isdigit():
                lookup = int(identifier)
            entity = await self.client.get_entity(lookup)
            peer_id = telethon_utils.get_peer_id(entity)
            raw_id = getattr(entity, "id", None)
            # Use the STORED identifier as the dispatch label so per-channel
            # settings (lot, TP split, break-even, etc.) always match.
            label = identifier
            display = self._entity_label(entity, identifier)
            self.database.set_channel_resolution(label, display, "ok", "")
            mapping: dict[int, str] = {peer_id: label}
            if raw_id is not None:
                mapping[int(raw_id)] = label
                mapping[int(f"-100{raw_id}")] = label
            self.database.log_signal(
                label, None, f"Telegram listener watching {display} ({label})",
                None, None, "Telegram channel resolved", None, None, None, "info",
            )
            return mapping
        except Exception as exc:
            friendly = (
                f"Cannot listen to '{identifier}'. This Telegram account is not in that "
                f"channel, or the id is wrong. ({exc})"
            )
            message = friendly
            self.database.set_channel_resolution(identifier, "", "error", friendly)
            self.database.log_error("telegram_channel", message)
            self.database.log_signal(
                identifier, None, message, None, None,
                "Telegram channel setup failed", None, None, message, "failed",
            )
            return {}

    async def _poll_recent_messages(self, monitored: dict[int, str], since: datetime, message_callback):
        unique_channels = {}
        for peer_id, label in monitored.items():
            if peer_id < 0:
                unique_channels[label] = peer_id

        for label, peer_id in unique_channels.items():
            try:
                entity = await self.client.get_entity(peer_id)
                messages = await self.client.get_messages(entity, limit=5)
                for message in reversed(messages):
                    if not message or not message.raw_text:
                        continue
                    if stale_heads_up(message) or (message.date and message.date < since):
                        continue
                    self._dispatch_once(
                        peer_id,
                        message.id,
                        message.raw_text,
                        label,
                        message_callback,
                    )
            except Exception as exc:
                self.database.log_error(
                    "telegram_poll",
                    f"Could not poll recent messages for {label}: {exc}",
                )

    def _dispatch_once(self, peer_id: int, message_id: int, text: str, label: str, message_callback):
        key = (peer_id, message_id)
        if key in self.seen_message_keys:
            return
        self.seen_message_keys.add(key)
        message_callback(text, label, message_id)

    async def _event_peer_ids(self, event) -> set[int]:
        ids = set()
        for value in (getattr(event, "chat_id", None), getattr(event.message, "peer_id", None)):
            if isinstance(value, int):
                ids.add(value)
        try:
            chat = await event.get_chat()
            raw_id = getattr(chat, "id", None)
            if raw_id is not None:
                ids.add(int(raw_id))
                ids.add(int(f"-100{raw_id}"))
                ids.add(telethon_utils.get_peer_id(chat))
        except Exception:
            pass
        return ids

    async def _refresh_monitored(self, current: dict[int, str]) -> dict[int, str]:
        channels = [
            self._normalize_channel_identifier(row["identifier"])
            for row in self.database.list_channels(enabled_only=True)
        ]
        if not channels:
            self.startup_message = "No enabled channels"
            return {}
        try:
            await self._prime_dialogs()
            fresh = await self._resolve_channels(channels)
        except Exception as exc:
            self.database.log_error("telegram_reload", str(exc))
            return current
        if not fresh:
            return current
        names = ", ".join(sorted(set(fresh.values())))
        self.startup_message = f"Telegram listener watching {names}"
        return fresh

    @staticmethod
    def _normalize_channel_identifier(identifier: str) -> str:
        return normalize_channel_identifier(identifier)

    @staticmethod
    def _entity_label(entity, fallback: str) -> str:
        username = getattr(entity, "username", None)
        if username:
            return f"@{username}"
        title = getattr(entity, "title", None)
        if title:
            return title
        return fallback
