from django.contrib import admin, messages

from apps.practice.models import Exercise
from apps.quizzes.models import QuizQuestion

from .models import EXERCISES_PER_LESSON, QUESTIONS_PER_LESSON, Lesson, Module


class LessonInline(admin.TabularInline):
    model = Lesson
    fields = ("order", "slug", "title_ru", "title_qq", "is_published")
    extra = 0
    show_change_link = True


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ("order", "title_ru", "title_qq", "lessons_count", "is_published")
    list_display_links = ("order", "title_ru")
    list_editable = ("is_published",)
    prepopulated_fields = {"slug": ("title_ru",)}
    search_fields = ("title_ru", "title_qq", "slug")
    inlines = [LessonInline]
    fieldsets = (
        (None, {"fields": ("order", "slug", "is_published")}),
        ("Русский (RU)", {"fields": ("title_ru", "description_ru")}),
        ("Qaraqalpaqsha (QQ)", {"fields": ("title_qq", "description_qq")}),
    )

    @admin.display(description="Уроков")
    def lessons_count(self, obj):
        return obj.lessons.count()


class ExerciseInline(admin.StackedInline):
    model = Exercise
    extra = 0
    max_num = EXERCISES_PER_LESSON
    ordering = ("difficulty",)
    show_change_link = True
    fields = ("difficulty", "statement_ru", "statement_qq", "hint_ru", "hint_qq")
    classes = ("collapse",)


class QuizQuestionInline(admin.TabularInline):
    model = QuizQuestion
    extra = 0
    max_num = QUESTIONS_PER_LESSON
    ordering = ("number",)
    fields = ("number", "text_ru", "text_qq", "correct_option")
    show_change_link = True
    classes = ("collapse",)


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ("slug", "module", "order", "title_ru", "title_qq", "readiness", "is_published")
    list_filter = ("module", "is_published")
    list_select_related = ("module",)
    search_fields = ("slug", "title_ru", "title_qq")
    prepopulated_fields = {"slug": ("title_ru",)}
    readonly_fields = ("readiness", "created_at", "updated_at")
    inlines = [ExerciseInline, QuizQuestionInline]
    actions = ["publish_ready", "unpublish"]
    fieldsets = (
        (None, {"fields": ("module", "order", "slug", "is_published", "readiness")}),
        (
            "Русский (RU)",
            {"fields": ("title_ru", "analogy_ru", "theory_ru", "code_example_ru", "code_walkthrough_ru", "common_mistakes_ru")},
        ),
        (
            "Qaraqalpaqsha (QQ)",
            {"fields": ("title_qq", "analogy_qq", "theory_qq", "code_example_qq", "code_walkthrough_qq", "common_mistakes_qq")},
        ),
        ("Схема (общая для языков)", {"fields": ("diagram_format", "diagram")}),
        ("Служебное", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Готовность (задачи / вопросы)")
    def readiness(self, obj):
        c = obj.completeness()
        mark = "✅" if c["complete"] else "⚠️"
        return f"{mark} {c['exercises']}/{EXERCISES_PER_LESSON} · {c['questions']}/{QUESTIONS_PER_LESSON}"

    @admin.action(description="Опубликовать (только полные: 8 задач + 10 вопросов)")
    def publish_ready(self, request, queryset):
        done = 0
        for lesson in queryset:
            if lesson.completeness()["complete"]:
                lesson.is_published = True
                lesson.save(update_fields=["is_published"])
                done += 1
            else:
                self.message_user(request, f"{lesson.slug}: урок неполный, пропущен.", messages.WARNING)
        if done:
            self.message_user(request, f"Опубликовано уроков: {done}.", messages.SUCCESS)

    @admin.action(description="Снять с публикации")
    def unpublish(self, request, queryset):
        queryset.update(is_published=False)
