import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


def backfill_attempt_users(apps, schema_editor):
    ScenarioAttempt = apps.get_model('game', 'ScenarioAttempt')
    seen = set()
    pending = []

    attempts = (
        ScenarioAttempt.objects
        .select_related('training_round__membership')
        .order_by('submitted_at', 'pk')
    )
    for attempt in attempts.iterator():
        user_id = attempt.training_round.membership.user_id
        key = (user_id, attempt.scenario_id)
        attempt.user_id = user_id
        attempt.is_legacy_duplicate = key in seen
        seen.add(key)
        pending.append(attempt)
        if len(pending) >= 500:
            ScenarioAttempt.objects.bulk_update(
                pending,
                ('user', 'is_legacy_duplicate'),
                batch_size=500,
            )
            pending.clear()

    if pending:
        ScenarioAttempt.objects.bulk_update(
            pending,
            ('user', 'is_legacy_duplicate'),
            batch_size=500,
        )


class Migration(migrations.Migration):
    dependencies = [
        ('game', '0003_team_join_code_digest_team_league_hidden_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='scenario',
            name='sender_name',
            field=models.CharField(blank=True, default='', max_length=180),
        ),
        migrations.AddField(
            model_name='scenario',
            name='sender_address',
            field=models.EmailField(blank=True, default='', max_length=254),
        ),
        migrations.AddField(
            model_name='scenario',
            name='subject',
            field=models.CharField(blank=True, default='', max_length=200),
        ),
        migrations.AddField(
            model_name='scenario',
            name='body',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='scenario',
            name='link_text',
            field=models.CharField(blank=True, default='', max_length=180),
        ),
        migrations.AddField(
            model_name='scenario',
            name='link_url',
            field=models.URLField(blank=True, default='', max_length=500),
        ),
        migrations.AddField(
            model_name='scenario',
            name='explanation',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='scenarioattempt',
            name='is_legacy_duplicate',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AddField(
            model_name='scenarioattempt',
            name='user',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='scenario_attempts',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(backfill_attempt_users, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='scenarioattempt',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='scenario_attempts',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddConstraint(
            model_name='scenarioattempt',
            constraint=models.UniqueConstraint(
                condition=Q(('is_legacy_duplicate', False)),
                fields=('user', 'scenario'),
                name='user_scenario_attempt_unique',
            ),
        ),
    ]
