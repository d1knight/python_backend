from django.contrib import admin

from .models import Exercise


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ("lesson", "difficulty", "level_label", "short_statement")
    list_filter = ("lesson__module", "lesson")
    list_select_related = ("lesson",)
    search_fields = ("statement_ru", "statement_qq", "lesson__slug")
    ordering = ("lesson", "difficulty")
    fieldsets = (
        (None, {"fields": ("lesson", "difficulty")}),
        ("Русский (RU)", {"fields": ("statement_ru", "hint_ru", "solution_explanation_ru")}),
        ("Qaraqalpaqsha (QQ)", {"fields": ("statement_qq", "hint_qq", "solution_explanation_qq")}),
        ("Код", {"fields": ("starter_code", "test_code", "solution_code")}),
    )

    @admin.display(description="Уровень")
    def level_label(self, obj):
        return obj.Level(obj.level).label

    @admin.display(description="Условие")
    def short_statement(self, obj):
        return obj.statement_ru[:80]
