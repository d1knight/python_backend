from django.contrib import admin

from .models import TelegramProfile


@admin.register(TelegramProfile)
class TelegramProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "telegram_id", "telegram_username", "first_name", "linked_at")
    search_fields = ("user__username", "telegram_username", "telegram_id", "first_name")
    readonly_fields = ("linked_at",)
