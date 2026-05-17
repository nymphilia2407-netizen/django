from django.db import migrations


def fix_joined_at(apps, schema_editor):
    Participant = apps.get_model('chat', 'ConversationParticipant')
    for p in Participant.objects.select_related('conversation').all():
        p.joined_at = p.conversation.created_at
        p.save(update_fields=['joined_at'])


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0007_conversationparticipant_joined_at'),
    ]

    operations = [
        migrations.RunPython(fix_joined_at, migrations.RunPython.noop),
    ]
