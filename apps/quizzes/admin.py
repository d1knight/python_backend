from django.contrib import admin

from .models import QuizAttempt, QuizQuestion


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ("lesson", "number", "short_text", "correct_option")
    list_filter = ("lesson__module", "lesson")
    list_select_related = ("lesson",)
    search_fields = ("text_ru", "text_qq", "lesson__slug")
    ordering = ("lesson", "number")
    fieldsets = (
        (None, {"fields": ("lesson", "number", "correct_option")}),
        (
            "Русский (RU)",
            {"fields": ("text_ru", "option_1_ru", "option_2_ru", "option_3_ru", "option_4_ru", "explanation_ru")},
        ),
        (
            "Qaraqalpaqsha (QQ)",
            {"fields": ("text_qq", "option_1_qq", "option_2_qq", "option_3_qq", "option_4_qq", "explanation_qq")},
        ),
    )

    @admin.display(description="Вопрос")
    def short_text(self, obj):
        return obj.text_ru[:80]


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ("user", "lesson", "attempt_number", "score", "total", "passed", "started_at", "finished_at")
    list_filter = ("passed", "lesson__module", "lesson")
    list_select_related = ("user", "lesson")
    search_fields = ("user__username", "lesson__slug")
    date_hierarchy = "started_at"
    readonly_fields = [f.name for f in QuizAttempt._meta.fields]

    def has_add_permission(self, request):
        return False
