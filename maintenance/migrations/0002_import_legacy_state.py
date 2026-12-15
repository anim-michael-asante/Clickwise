from django.db import migrations
from django.utils import timezone


def import_legacy(apps, schema_editor):
    SiteConfiguration = apps.get_model('game', 'SiteConfiguration')
    MaintenanceWindow = apps.get_model('maintenance', 'MaintenanceWindow')
    AuditEvent = apps.get_model('maintenance', 'MaintenanceAuditEvent')
    legacy = SiteConfiguration.objects.filter(singleton_id=1, maintenance_mode=True).first()
    if not legacy:
        return
    started_at = legacy.maintenance_started_at or timezone.now()
    window = MaintenanceWindow.objects.create(
        title='Legacy maintenance mode',
        message='The site is temporarily unavailable while maintenance is in progress.',
        start_at=started_at,
        status='active',
    )
    AuditEvent.objects.create(
        window=window,
        action='imported',
        occurred_at=timezone.now(),
        details={'source': 'game.SiteConfiguration.maintenance_mode'},
    )


class Migration(migrations.Migration):
    dependencies = [
        ('game', '0006_siteconfiguration'),
        ('maintenance', '0001_initial'),
    ]

    operations = [migrations.RunPython(import_legacy, migrations.RunPython.noop)]
