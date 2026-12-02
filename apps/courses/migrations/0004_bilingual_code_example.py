"""Пример кода становится двуязычным: строки, комментарии и docstring пишутся на языке урока."""
from django.db import migrations, models
from django.db.models import F


def copy_ru_to_qq(apps, schema_editor):
    Lesson = apps.get_model("courses", "Lesson")
    Lesson.objects.update(code_example_qq=F("code_example_ru"))


class Migration(migrations.Migration):
    dependencies = [
        ("courses", "0003_alter_lesson_diagram_format"),
    ]

    operations = [
        migrations.RenameField("lesson", "code_example", "code_example_ru"),
        migrations.AlterField(
            "lesson", "code_example_ru", models.TextField(verbose_name="Пример кода (RU)"),
        ),
        migrations.AddField(
            "lesson", "code_example_qq", models.TextField(default="", verbose_name="Пример кода (QQ)"),
            preserve_default=False,
        ),
        migrations.RunPython(copy_ru_to_qq, migrations.RunPython.noop),
    ]
