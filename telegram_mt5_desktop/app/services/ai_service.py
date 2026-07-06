"""
AI signal analysis using Claude API.
Parses AND scores trading signals in a single API call.
"""
import json
import logging

logger = logging.getLogger(__name__)


class AIService:
    """Wraps Claude API for signal parsing and quality scoring."""

    # Sonnet over Haiku: signal validity judgment (e.g. SELL SL belongs ABOVE
    # entry) needs reliable reasoning — Haiku got direction rules backwards
    # and rejected valid signals. Cost at typical volume is still pennies.
    MODEL = "claude-sonnet-4-6"

    def __init__(self, api_key: str):
        import anthropic
        self.client = anthropic.Anthropic(api_key=api_key)

    def analyze_signal(self, raw_text: str) -> dict:
        """
        Parse and score a trading signal in one API call.

        Returns dict with:
          direction (str|None), symbol (str|None),
          entry (float|None), entry_low (float|None), entry_high (float|None),
          sl (float|None), tp_levels (list[float]),
          score (int 1-10), score_reason (str), is_valid (bool)

        Raises Exception on API error (caller should catch and fall back to regex).
        """
        message = self.client.messages.create(
            model=self.MODEL,
            max_tokens=512,
            messages=[{
                "role": "user",
                "content": (
                    "Analyze this Telegram trading signal and return ONLY a JSON object.\n\n"
                    f"Signal: {raw_text}\n\n"
                    "Return ONLY valid JSON with these exact fields:\n"
                    "{\n"
                    '  "direction": "BUY" or "SELL" or null,\n'
                    '  "symbol": "e.g. EURUSD, XAUUSD, BTCUSD" or null,\n'
                    '  "entry": entry_price_float or null,\n'
                    '  "entry_low": lower_range_float or null,\n'
                    '  "entry_high": upper_range_float or null,\n'
                    '  "sl": stop_loss_float or null,\n'
                    '  "tp_levels": [every TP level as a float — include ALL of them '
                    '(TP1, TP2, TP3, TP4...), in the order written, even if a level '
                    'looks out of order or duplicated],\n'
                    '  "score": integer_1_to_10,\n'
                    '  "score_reason": "brief reason",\n'
                    '  "is_valid": true_if_real_trading_signal\n'
                    "}\n\n"
                    "CRITICAL direction rules (do not get these backwards):\n"
                    "- BUY  (long):  SL must be BELOW entry; TPs must be ABOVE entry.\n"
                    "- SELL (short): SL must be ABOVE entry; TPs must be BELOW entry.\n"
                    "An SL above entry on a SELL is CORRECT and NORMAL — never call it invalid.\n"
                    "An SL below entry on a BUY is CORRECT and NORMAL — never call it invalid.\n"
                    "Also: entry ranges like '4083-81' are shorthand for 4083-4081 "
                    "(the second number reuses the leading digits of the first).\n\n"
                    "Scoring criteria:\n"
                    "9-10: Perfect — clear direction, realistic SL, 2+ TPs, R:R > 2:1\n"
                    "7-8: Good — all fields present, acceptable R:R\n"
                    "5-6: Mediocre — missing some info or poor R:R\n"
                    "3-4: Poor — missing SL or TP, very poor R:R\n"
                    "1-2: Invalid — not a real trading signal\n"
                    "Only mark is_valid=false when it is clearly NOT a trade instruction "
                    "(chatter, marketing, results recap) or essential fields are missing. "
                    "Poor risk/reward alone means a LOW SCORE, not is_valid=false.\n"
                    "If the SL looks like a TYPO (it sits on the wrong side for the "
                    "direction but everything else is a clear trade instruction), keep "
                    "is_valid=true, return the SL exactly as written, and note the "
                    "suspected typo in score_reason — the system repairs obvious typos.\n\n"
                    "Return ONLY the JSON object, no markdown, no explanation."
                ),
            }],
        )

        raw = message.content[0].text.strip()
        # Strip markdown code fences if model adds them
        if raw.startswith("```"):
            parts = raw.split("```")
            raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

        result = json.loads(raw)
        # Normalise types
        result.setdefault("tp_levels", [])
        result.setdefault("is_valid", True)
        result.setdefault("score", 5)
        result.setdefault("score_reason", "")
        return result
