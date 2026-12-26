from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from learn.models import EmailLab
from maintenance.models import MaintenanceNotification, MaintenanceWindow

from .models import (
    Organization,
    OrganizationMembership,
    Plan,
    TrainingNotification,
    TrainingSchedule,
)
from .tasks import dispatch_training_notifications


class TrainingNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.plan = Plan.objects.get(code='free')
        cls.admin = user_model.objects.create_user(
            username='training_admin', password='test-password', is_staff=True,
        )
        cls.org = Organization.objects.create(name='Northwind', plan=cls.plan, created_by=cls.admin)
        cls.other_org = Organization.objects.create(name='Contoso', plan=cls.plan, created_by=cls.admin)
        OrganizationMembership.objects.create(
            organization=cls.org, user=cls.admin, role=OrganizationMembership.Role.ADMIN,
        )
        cls.assigned = user_model.objects.create_user(username='assigned', password='test-password')
        cls.unassigned = user_model.objects.create_user(username='unassigned', password='test-password')
        cls.outsider = user_model.objects.create_user(username='outsider', password='test-password')
        cls.assigned_membership = OrganizationMembership.objects.create(
            organization=cls.org, user=cls.assigned,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        OrganizationMembership.objects.create(
            organization=cls.org, user=cls.unassigned,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        OrganizationMembership.objects.create(
            organization=cls.other_org, user=cls.outsider,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        cls.lab = EmailLab.objects.create(
            slug='training-notice-lab', title='Invoice review practice',
            difficulty=EmailLab.Difficulty.EASY, is_phishing=True,
            category='Invoices', sender_name='Billing team',
            sender_email='billing@training.test', subject='Review invoice',
            body_html='<p>Review this invoice.</p>', correct_verdict='phishing',
            explanation='Check the sender.', safe_action='Use the known portal.',
            is_active=True,
        )

    def make_schedule(self, scheduled_at=None):
        schedule = TrainingSchedule.objects.create(
            organization=self.org, lab=self.lab, created_by=self.admin,
            scheduled_at=scheduled_at or timezone.now() + timedelta(days=1),
        )
        schedule.assigned_members.add(self.assigned_membership)
        return schedule

    def test_only_assigned_user_in_organization_is_notified(self):
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        self.assertQuerySetEqual(
            TrainingNotification.objects.values_list('recipient_id', flat=True),
            [self.assigned.pk],
        )

    def test_admin_schedule_creation_persists_assignments_and_notifies(self):
        self.client.force_login(self.admin)
        start = timezone.now() + timedelta(days=2)
        response = self.client.post('/dashboard/training/schedules/', {
            'action': 'create',
            'lab': self.lab.pk,
            'memberships': [self.assigned_membership.pk],
            'scheduled_at': timezone.localtime(start).strftime('%Y-%m-%dT%H:%M'),
        })
        self.assertRedirects(response, '/dashboard/training/schedules/', fetch_redirect_response=False)
        schedule = TrainingSchedule.objects.get(organization=self.org, lab=self.lab)
        self.assertTrue(schedule.assignments.filter(membership=self.assigned_membership).exists())
        self.assertTrue(TrainingNotification.objects.filter(schedule=schedule, recipient=self.assigned).exists())

    def test_admin_schedule_page_renders_existing_schedules(self):
        self.make_schedule()
        self.client.force_login(self.admin)
        response = self.client.get('/dashboard/training/schedules/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invoice review practice')

    def make_maintenance_notice(self, recipient, *, created_at=None):
        window = MaintenanceWindow.objects.create(
            title='Database maintenance',
            message='A short service update is planned.',
            start_at=timezone.now() + timedelta(days=4),
            status=MaintenanceWindow.Status.SCHEDULED,
        )
        values = {'recipient': recipient, 'window': window, 'event': MaintenanceNotification.Event.SCHEDULED}
        if created_at:
            values['created_at'] = created_at
        return MaintenanceNotification.objects.create(**values)

    def test_bell_dropdown_and_notifications_page_share_items_and_unread_count(self):
        self.make_maintenance_notice(self.assigned)
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        self.client.force_login(self.assigned)
        response = self.client.get('/dashboard/notifications/')
        self.assertEqual(response.context['all_notifications_unread_count'], 2)
        self.assertEqual(response.context['notification_unread_count'], 2)
        self.assertEqual(response.context['notification_total_count'], 2)
        self.assertEqual(len(response.context['latest_notifications']), 2)
        self.assertContains(response, 'data-notification-badge>2</span>')
        self.assertContains(response, 'Database maintenance')
        self.assertContains(response, 'Invoice review practice')
        participant_home = self.client.get('/dashboard/practice/')
        self.assertEqual(participant_home.context['all_notifications_unread_count'], 2)
        self.assertContains(participant_home, 'notification-popover')
        self.assertContains(participant_home, 'data-notification-badge>2</span>')

    def test_shared_bell_badge_formats_zero_two_and_twelve_unread(self):
        self.client.force_login(self.assigned)
        zero = self.client.get('/dashboard/practice/')
        self.assertEqual(zero.context['all_notifications_unread_count'], 0)
        self.assertContains(zero, 'aria-label="Notifications"')
        self.assertContains(zero, 'data-notification-badge hidden')

        self.make_maintenance_notice(self.assigned)
        self.make_maintenance_notice(self.assigned)
        two = self.client.get('/dashboard/practice/')
        self.assertEqual(two.context['all_notifications_unread_count'], 2)
        self.assertContains(two, 'aria-label="Notifications, 2 unread"')
        self.assertContains(two, 'data-notification-badge>2</span>')

        for index in range(10):
            TrainingNotification.objects.create(
                recipient=self.assigned,
                title='Training scheduled',
                training_name=f'Practice lab {index}',
                scheduled_at=timezone.now() + timedelta(days=index + 1),
            )
        twelve = self.client.get('/dashboard/practice/')
        self.assertEqual(twelve.context['all_notifications_unread_count'], 12)
        self.assertContains(twelve, 'aria-label="Notifications, 12 unread"')
        self.assertContains(twelve, 'data-notification-badge>9+</span>')
        self.assertContains(twelve, 'Notifications <span data-notification-count>(12)</span>')

    def test_clicking_maintenance_notice_marks_read_and_opens_its_details(self):
        notice = self.make_maintenance_notice(self.assigned)
        self.client.force_login(self.assigned)
        response = self.client.post(
            f'/dashboard/notifications/maintenance/{notice.pk}/open/',
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'A short service update is planned.')
        notice.refresh_from_db()
        self.assertIsNotNone(notice.read_at)

    def test_ended_maintenance_replaces_started_item_and_marks_window_read_as_one(self):
        window = MaintenanceWindow.objects.create(
            title='Database maintenance',
            message='Maintenance in progress. We are performing maintenance.',
            start_at=timezone.now() - timedelta(days=10),
            end_at=timezone.now() - timedelta(days=9),
            status=MaintenanceWindow.Status.COMPLETED,
        )
        started = MaintenanceNotification.objects.create(
            recipient=self.assigned,
            window=window,
            event=MaintenanceNotification.Event.STARTED,
            created_at=timezone.now() - timedelta(days=10),
        )
        ended = MaintenanceNotification.objects.create(
            recipient=self.assigned,
            window=window,
            event=MaintenanceNotification.Event.ENDED,
            created_at=timezone.now() - timedelta(days=9),
        )
        self.client.force_login(self.assigned)
        page = self.client.get('/dashboard/notifications/')
        rows = [item for item in page.context['notification_items'] if item['kind'] == 'maintenance']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['title'], 'Maintenance ended')
        self.assertIn('service is back', rows[0]['message'])
        self.assertNotIn('Maintenance in progress', rows[0]['message'])
        response = self.client.post(f'/dashboard/notifications/maintenance/{ended.pk}/open/')
        self.assertEqual(response.status_code, 200)
        started.refresh_from_db()
        ended.refresh_from_db()
        self.assertIsNotNone(started.read_at)
        self.assertIsNotNone(ended.read_at)

    def test_mark_all_as_read_clears_both_notification_sources(self):
        maintenance_notice = self.make_maintenance_notice(self.assigned)
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        training_notice = TrainingNotification.objects.get(schedule=schedule, recipient=self.assigned)
        self.client.force_login(self.assigned)
        response = self.client.post('/maintenance/notifications/read/')
        self.assertRedirects(response, '/dashboard/notifications/?side=participant', fetch_redirect_response=False)
        maintenance_notice.refresh_from_db()
        training_notice.refresh_from_db()
        self.assertIsNotNone(maintenance_notice.read_at)
        self.assertIsNotNone(training_notice.read_at)

    def test_notifications_are_scoped_to_the_logged_in_user(self):
        self.make_maintenance_notice(self.assigned)
        outsider_notice = self.make_maintenance_notice(self.outsider)
        outsider_notice.window.title = 'Private maintenance title'
        outsider_notice.window.save(update_fields=('title',))
        other_schedule = TrainingSchedule.objects.create(
            organization=self.other_org,
            lab=self.lab,
            created_by=self.admin,
            scheduled_at=timezone.now() + timedelta(days=2),
        )
        other_schedule.assigned_members.add(
            OrganizationMembership.objects.get(organization=self.other_org, user=self.outsider),
        )
        dispatch_training_notifications(other_schedule.pk)
        private_training = TrainingNotification.objects.get(schedule=other_schedule)
        private_training.training_name = 'Private training title'
        private_training.save(update_fields=('training_name',))
        self.client.force_login(self.assigned)
        response = self.client.get('/dashboard/notifications/')
        self.assertContains(response, 'Database maintenance')
        self.assertNotContains(response, 'Private maintenance title')
        self.assertEqual(response.context['notification_total_count'], 1)

    def test_notification_dropdown_has_desktop_and_mobile_layout_rules(self):
        stylesheet = Path(__file__).resolve().parents[1] / 'static' / 'css' / 'notifications.css'
        css = stylesheet.read_text(encoding='utf-8')
        self.assertIn('width: min(380px, calc(100vw - 24px))', css)
        self.assertIn('max-height: 70vh', css)
        self.assertIn('@media (max-width: 600px)', css)
        self.assertIn('width: 100vw', css)
        self.assertIn('left: 0', css)
        self.assertIn('.notification-row:hover, .notification-row:focus-visible', css)

    def test_running_dispatch_twice_does_not_duplicate(self):
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        dispatch_training_notifications(schedule.pk)
        self.assertEqual(TrainingNotification.objects.filter(schedule=schedule).count(), 1)

    def test_notifications_page_shows_training_name_and_schedule_time(self):
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        self.client.force_login(self.assigned)
        response = self.client.get('/dashboard/notifications/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invoice review practice')
        self.assertContains(response, timezone.localtime(schedule.scheduled_at).strftime('%b'))

    def test_participant_notifications_use_participant_layout_without_admin_controls(self):
        self.client.force_login(self.assigned)
        response = self.client.get('/dashboard/notifications/?side=participant')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'participant-navigation')
        self.assertContains(response, 'Home')
        self.assertContains(response, 'Learn')
        self.assertContains(response, 'Play')
        self.assertContains(response, 'League')
        self.assertContains(response, 'participant-footer')
        self.assertNotContains(response, 'app-sidebar')
        self.assertNotContains(response, 'Search people')

    def test_admin_notifications_use_admin_layout(self):
        self.client.force_login(self.admin)
        response = self.client.get('/dashboard/notifications/?side=admin')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'app-sidebar')
        self.assertContains(response, 'Search people')
        self.assertNotContains(response, 'participant-footer')

    def test_user_with_both_roles_can_keep_the_requested_participant_side(self):
        self.client.force_login(self.admin)
        response = self.client.get('/dashboard/notifications/?side=participant')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'participant-navigation')
        self.assertNotContains(response, 'app-sidebar')

    def test_participant_cannot_open_admin_pages_or_people_search_by_url(self):
        self.client.force_login(self.assigned)
        for url in ('/dashboard/participants/', '/admin-panel/reports/', '/dashboard/participants/?search=assigned'):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertIn(response.status_code, (302, 403))

    def test_click_marks_read_redirects_to_lab_and_lowers_unread_count(self):
        schedule = self.make_schedule(timezone.now() - timedelta(minutes=1))
        dispatch_training_notifications(schedule.pk)
        notice = TrainingNotification.objects.get(schedule=schedule, recipient=self.assigned)
        self.client.force_login(self.assigned)
        response = self.client.post(f'/dashboard/notifications/training/{notice.pk}/open/')
        self.assertRedirects(response, f'/learn/labs/{self.lab.slug}/', fetch_redirect_response=False)
        notice.refresh_from_db()
        self.assertIsNotNone(notice.read_at)
        page = self.client.get('/dashboard/notifications/')
        self.assertEqual(page.context['all_notifications_unread_count'], 0)

    def test_another_users_notification_is_not_openable_or_marked_read(self):
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        notice = TrainingNotification.objects.get(schedule=schedule, recipient=self.assigned)
        self.client.force_login(self.unassigned)
        response = self.client.post(f'/dashboard/notifications/{notice.pk}/open/')
        self.assertEqual(response.status_code, 404)
        notice.refresh_from_db()
        self.assertIsNone(notice.read_at)

    def test_non_admin_cannot_schedule(self):
        self.client.force_login(self.unassigned)
        response = self.client.get('/dashboard/training/schedules/')
        self.assertIn(response.status_code, (403, 404))

    def test_edit_updates_notice_cancel_notifies_and_delete_removes_link(self):
        schedule = self.make_schedule()
        dispatch_training_notifications(schedule.pk)
        notice = TrainingNotification.objects.get(schedule=schedule, recipient=self.assigned)
        revised_time = timezone.now() + timedelta(days=3)
        self.client.force_login(self.admin)
        response = self.client.post('/dashboard/training/schedules/', {
            'action': 'edit',
            'schedule_id': schedule.pk,
            'lab': self.lab.pk,
            'memberships': [self.assigned_membership.pk],
            'scheduled_at': timezone.localtime(revised_time).strftime('%Y-%m-%dT%H:%M'),
        })
        self.assertRedirects(response, '/dashboard/training/schedules/', fetch_redirect_response=False)
        notice.refresh_from_db()
        self.assertEqual(TrainingNotification.objects.filter(schedule=schedule).count(), 1)
        self.assertEqual(notice.scheduled_at, TrainingSchedule.objects.get(pk=schedule.pk).scheduled_at)
        response = self.client.post('/dashboard/training/schedules/', {
            'action': 'cancel', 'schedule_id': schedule.pk,
        })
        self.assertRedirects(response, '/dashboard/training/schedules/', fetch_redirect_response=False)
        notice.refresh_from_db()
        self.assertEqual(notice.title, 'Training cancelled')
        self.assertIsNotNone(notice.cancelled_at)
        response = self.client.post('/dashboard/training/schedules/', {
            'action': 'delete', 'schedule_id': schedule.pk,
        })
        self.assertRedirects(response, '/dashboard/training/schedules/', fetch_redirect_response=False)
        notice.refresh_from_db()
        self.assertIsNone(notice.schedule_id)
        self.client.force_login(self.assigned)
        response = self.client.post(f'/dashboard/notifications/{notice.pk}/open/')
        self.assertRedirects(response, '/dashboard/notifications/', fetch_redirect_response=False)

    @override_settings(TIME_ZONE='Pacific/Auckland')
    def test_prestart_view_displays_configured_local_timezone(self):
        start = timezone.now() + timedelta(days=1)
        schedule = self.make_schedule(start)
        dispatch_training_notifications(schedule.pk)
        notice = TrainingNotification.objects.get(schedule=schedule, recipient=self.assigned)
        self.client.force_login(self.assigned)
        response = self.client.post(f'/dashboard/notifications/{notice.pk}/open/')
        self.assertEqual(response.status_code, 200)
        local_start = timezone.localtime(start, timezone.get_current_timezone())
        self.assertContains(response, local_start.strftime('%b'))
        self.assertContains(response, local_start.strftime('%Z'))
