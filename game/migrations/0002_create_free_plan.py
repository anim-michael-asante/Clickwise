from django.db import migrations


def create_free_plan(apps, schema_editor):
    Plan = apps.get_model('game', 'Plan')
    Plan.objects.using(schema_editor.connection.alias).get_or_create(
        code='free',
        defaults={
            'name': 'Free',
            'seat_limit': 50,
            'is_active': True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ('game', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_free_plan, migrations.RunPython.noop),
    ]
