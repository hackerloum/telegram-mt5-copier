"""
AI signal analysis using Claude API.
Parses AND scores trading signals in a single API call.
"""
import json
import logging

logger = logging.getLogger(__name__)


class AIService:
    """Wraps Claude API for signal parsing and quality scoring."""

    MODEL = "claude-haiku-4-5"  # Fast and cheap for signal parsing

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
                    '  "tp_levels": [tp1_float, tp2_float],\n'
                    '  "score": integer_1_to_10,\n'
                    '  "score_reason": "brief reason",\n'
                    '  "is_valid": true_if_real_trading_signal\n'
                    "}\n\n"
                    "Scoring criteria:\n"
                    "9-10: Perfect — clear direction, realistic SL, 2+ TPs, R:R > 2:1\n"
                    "7-8: Good — all fields present, acceptable R:R\n"
                    "5-6: Mediocre — missing some info or poor R:R\n"
                    "3-4: Poor — missing SL or TP, very poor R:R\n"
                    "1-2: Invalid — not a real trading signal\n\n"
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
