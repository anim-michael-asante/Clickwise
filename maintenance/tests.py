from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import MaintenanceAuditEvent, MaintenanceLock, MaintenanceNotification, MaintenanceWindow
from .services import get_current_window, invalidate_window_cache
from .middleware import MaintenanceModeMiddleware


class MaintenanceWindowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = get_user_model().objects.create_superuser(
            username='maintenance-admin', email='admin@example.test', password='test-password-123',
        )
        self.user = get_user_model().objects.create_user(
            username='maintenance-user', password='test-password-123',
        )
        MaintenanceLock.objects.get_or_create(singleton_id=1)

    def make_window(self, *, start=None, end=None, status=MaintenanceWindow.Status.ACTIVE):
        return MaintenanceWindow.objects.create(
            title='Planned work', message='A short maintenance message',
            start_at=start or timezone.now() - timedelta(minutes=1), end_at=end, status=status,
        )

    def test_active_window_returns_503_but_superuser_and_login_bypass(self):
        self.make_window(end=timezone.now() + timedelta(minutes=30))
        invalidate_window_cache()
        self.assertIsNotNone(get_current_window())
        self.client.force_login(self.user)
        from django.test import RequestFactory
        request = RequestFactory().get(reverse('learn:paths'))
        self.assertFalse(MaintenanceModeMiddleware._exempt(request))
        response = self.client.get(reverse('learn:paths'))
        self.assertEqual(response.status_code, 503)
        self.assertIn('Retry-After', response)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('game:dashboard')).status_code, 200)

    def test_start_exact_time_is_active_and_exact_end_is_inactive(self):
        now = timezone.now()
        window = self.make_window(start=now, end=now + timedelta(minutes=1), status=MaintenanceWindow.Status.SCHEDULED)
        invalidate_window_cache()
        self.assertEqual(get_current_window(now)['id'], window.pk)
        self.assertIsNone(get_current_window(window.end_at))

    def test_control_requires_superuser_and_can_start_end_and_cancel(self):
        url = reverse('maintenance:control')
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url, {'action': 'start'}).status_code, 403)
        self.client.force_login(self.admin)
        start = self.client.post(url, {
            'action': 'start', 'title': 'Emergency work', 'message': 'Back soon',
            'end_at': timezone.localtime(timezone.now() + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
        })
        self.assertEqual(start.status_code, 302)
        active = MaintenanceWindow.objects.get(title='Emergency work')
        self.assertEqual(active.status, MaintenanceWindow.Status.ACTIVE)
        self.assertTrue(MaintenanceAuditEvent.objects.filter(window=active, action='started').exists())
        self.assertTrue(MaintenanceNotification.objects.filter(window=active, event='started').exists())
        self.client.post(url, {'action': 'end', 'window_id': active.pk})
        active.refresh_from_db()
        self.assertEqual(active.status, MaintenanceWindow.Status.COMPLETED)

        scheduled = self.make_window(start=timezone.now() + timedelta(days=2), status=MaintenanceWindow.Status.SCHEDULED)
        result = self.client.post(url, {'action': 'cancel', 'window_id': scheduled.pk})
        self.assertEqual(result.status_code, 302)
        scheduled.refresh_from_db()
        self.assertEqual(scheduled.status, MaintenanceWindow.Status.CANCELLED)

    def test_overlapping_window_validation_rejects_conflict(self):
        start = timezone.now() + timedelta(days=1)
        self.make_window(start=start, end=start + timedelta(hours=2), status=MaintenanceWindow.Status.SCHEDULED)
        conflict = MaintenanceWindow(
            title='Overlap', message='Conflict', start_at=start + timedelta(hours=1),
            end_at=start + timedelta(hours=3), status=MaintenanceWindow.Status.SCHEDULED,
        )
        with self.assertRaises(ValidationError):
            conflict.full_clean()

    def test_poll_exposes_upcoming_maintenance(self):
        start = timezone.now() + timedelta(hours=1)
        self.make_window(start=start, end=start + timedelta(hours=1), status=MaintenanceWindow.Status.SCHEDULED)
        invalidate_window_cache()
        self.client.force_login(self.user)
        response = self.client.get(reverse('maintenance:status'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Upcoming maintenance')
        self.assertContains(response, 'data-maintenance-updated')
