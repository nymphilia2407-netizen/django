from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0008_fix_joined_at_defaults'),
    ]

    operations = [
        migrations.AddField(
            model_name='conversationparticipant',
            name='last_acknowledged_announcement_id',
            field=models.BigIntegerField(blank=True, null=True, verbose_name='已确认的最新群公告 ID'),
        ),
        migrations.AddField(
            model_name='conversationparticipant',
            name='announcement_acknowledged_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='群公告确认时间'),
        ),
        migrations.AddField(
            model_name='groupannouncement',
            name='updated_at',
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
    ]
