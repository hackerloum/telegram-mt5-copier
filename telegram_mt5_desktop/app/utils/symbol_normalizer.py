ALIASES = {
    "GOLD": "XAUUSD",
    "XAU/USD": "XAUUSD",
    "XAUUSD": "XAUUSD",
}


def normalize_symbol(symbol: str) -> str:
    clean = symbol.strip().upper().replace(" ", "")
    return ALIASES.get(clean, clean)

