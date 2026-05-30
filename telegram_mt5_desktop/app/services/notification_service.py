import urllib.parse
import urllib.request


class NotificationService:
    def __init__(self, settings):
        self.settings = settings

    def send(self, message: str) -> None:
        risk = self.settings.all_risk_settings()
        if not risk["telegram_alerts_enabled"]:
            return
        token = risk["telegram_bot_token"]
        chat_id = risk["telegram_alert_chat_id"]
        if not token or not chat_id:
            return
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": message}).encode()
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            urllib.request.urlopen(url, data=data, timeout=8).read()
        except Exception:
            pass

