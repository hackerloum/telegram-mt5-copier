import re

# Telethon treats a channel id as "marked" once it is at or below this.
# Web Telegram shows the short form (-3684560419). The marked form inserts
# 100 after the minus (-1003684560419).
_MARKED_CHANNEL_MIN = -10**12


def normalize_channel_identifier(identifier: str) -> str:
    """Turn a pasted channel link or short id into the id the listener stores."""
    raw = (identifier or "").strip()
    if not raw:
        return raw

    web = re.search(r"web\.telegram\.org/[^\s#]*#(-?\d+)", raw, re.IGNORECASE)
    if web:
        return expand_numeric_channel_id(web.group(1))

    private = re.search(r"(?:https?://)?t\.me/c/(\d+)", raw, re.IGNORECASE)
    if private:
        return expand_numeric_channel_id(private.group(1))

    public = re.search(r"(?:https?://)?t\.me/([^/?#\s]+)", raw, re.IGNORECASE)
    if public:
        slug = public.group(1)
        if slug.lower() not in {"c", "joinchat", "share", "+"}:
            raw = slug

    if raw.lstrip("-").isdigit():
        return expand_numeric_channel_id(raw)

    if raw and not raw.startswith("@"):
        return f"@{raw.lstrip('@')}"
    return raw


def expand_numeric_channel_id(value: str) -> str:
    number = int(str(value).strip())
    if number <= _MARKED_CHANNEL_MIN:
        return str(number)
    digits = str(abs(number))
    # Short web ids and t.me/c ids are long. Small negative numbers are basic
    # groups and must stay as they are.
    if len(digits) >= 9:
        return f"-100{digits}"
    return str(number)
