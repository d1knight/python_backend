from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.telegram_bot import telegram_api_call


class Command(BaseCommand):
    help = "Зарегистрировать HTTPS-вебхук и команды меню для Telegram-бота."

    def add_arguments(self, parser):
        parser.add_argument(
            "--base-url",
            default="https://python.mdauletov.uz",
            help="Публичный HTTPS URL сайта без завершающего слэша.",
        )

    def handle(self, *args, **opts):
        if not settings.TELEGRAM_BOT_TOKEN:
            raise CommandError("Задайте BOT_TOKEN в переменных окружения (.env / edtech.env).")
        if not settings.TELEGRAM_WEBHOOK_SECRET:
            raise CommandError("Задайте TELEGRAM_WEBHOOK_SECRET в переменных окружения (.env / edtech.env).")

        me = telegram_api_call("getMe", {})
        if not me:
            raise CommandError("Не удалось подключиться к Telegram API (проверьте BOT_TOKEN).")
        bot_username = me["result"].get("username", "")

        webhook_url = f"{opts['base_url'].rstrip('/')}/api/telegram/webhook/{settings.TELEGRAM_WEBHOOK_SECRET}/"
        res = telegram_api_call("setWebhook", {"url": webhook_url, "allowed_updates": ["message"]})
        if not res:
            raise CommandError("Не удалось установить вебхук.")

        telegram_api_call(
            "setMyCommands",
            {
                "commands": [
                    {"command": "start", "description": "Начало / Baslaw"},
                    {"command": "register", "description": "Регистрация аккаунта / Dizimnen ótiw"},
                    {"command": "reset", "description": "Код сброса пароля / Paroldi tiklew"},
                    {"command": "cancel", "description": "Отменить шаг / Bıykar etiw"},
                ]
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"OK: бот @{bot_username} подключён к вебхуку {opts['base_url'].rstrip('/')}/api/telegram/webhook/***/"
            )
        )
