from django.db import migrations, models


def ensure_conversation_avatar_column(apps, schema_editor):
    """旧库在 0001 应用后若曾缺少 avatar 列，补列以避免查询 Conversation 时 500。"""
    Conversation = apps.get_model("chat", "Conversation")
    table = Conversation._meta.db_table
    connection = schema_editor.connection

    with connection.cursor() as cursor:
        desc = connection.introspection.get_table_description(cursor, table)
    names = {col.name for col in desc}
    if "avatar" in names:
        return

    field = models.TextField(blank=True, default="")
    field.set_attributes_from_name("avatar")
    schema_editor.add_field(Conversation, field)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("chat", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(ensure_conversation_avatar_column, noop_reverse),
    ]
