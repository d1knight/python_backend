import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.telegram_bot import process_telegram_update, telegram_api_call


class Command(BaseCommand):
    help = "Запустить Telegram-бота в режиме long polling для локальной разработки."

    def handle(self, *args, **opts):
        if not settings.TELEGRAM_BOT_TOKEN:
            raise CommandError("Задайте BOT_TOKEN в .env")
        telegram_api_call("deleteWebhook", {"drop_pending_updates": False})
        me = telegram_api_call("getMe", {})
        if not me:
            raise CommandError("Неверный BOT_TOKEN или нет связи с api.telegram.org")
        self.stdout.write(self.style.SUCCESS(f"Polling запущен для @{me['result'].get('username')}..."))

        offset = 0
        while True:
            resp = telegram_api_call("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message"]}, timeout=35)
            if not resp:
                time.sleep(2)
                continue
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                try:
                    process_telegram_update(upd)
                except Exception as exc:
                    self.stderr.write(f"Ошибка обработки update {upd.get('update_id')}: {exc}")
