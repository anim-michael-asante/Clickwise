import re
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .views import ClickwisePasswordResetView

from .models import UserProfile
from .models import TourProgress
from .tour_config import TOUR_VERSION, tour_steps

User = get_user_model()


class SignUpAndOnboardingTourTests(TestCase):
    def signup_data(self, **overrides):
        data = {
            'first_name': 'Avery',
            'middle_name': 'Morgan',
            'last_name': 'Lee',
            'username': 'Avery.Lee_7',
            'email': 'avery@example.test',
            'password1': 'River!Cedar_927',
            'password2': 'River!Cedar_927',
        }
        data.update(overrides)
        return data

    def test_signup_creates_user_and_profile_without_revealing_account_state(self):
        response = self.client.post(reverse('signup'), self.signup_data())

        self.assertRedirects(response, reverse('signup'), fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)
        user = User.objects.get(username='avery.lee_7')
        self.assertEqual(user.first_name, 'Avery')
        self.assertEqual(user.last_name, 'Lee')
        self.assertEqual(user.email, 'avery@example.test')
        self.assertTrue(user.check_password('River!Cedar_927'))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(UserProfile.objects.get(user=user).middle_name, 'Morgan')
        self.assertContains(self.client.get(reverse('signup')), 'If your sign-up details were accepted, you can sign in now.')


    def setUp(self):
        cache.clear()

    def test_new_accounts_get_unstarted_tour_and_existing_accounts_do_not(self):
        user = User.objects.create_user(username='new-learner', password='safe-test-password')
        progress = TourProgress.objects.get(user=user)
        self.assertEqual(progress.tour_version, TOUR_VERSION)
        self.assertEqual(progress.status, TourProgress.Status.NOT_STARTED)

        progress.delete()
        self.client.force_login(user)
        response = self.client.get(reverse('game:player-home'))
        self.assertNotContains(response, 'id="clickwise-tour"')

    def test_tour_state_persists_and_resume_config_is_rendered(self):
        user = User.objects.create_user(username='tour-learner', password='safe-test-password')
        self.client.force_login(user)

        response = self.client.get(reverse('game:player-home'))
        self.assertContains(response, 'id="clickwise-tour"')
        self.assertContains(response, 'tour-learner')
        self.assertNotContains(response, 'Welcome, tour-learner')
        self.assertContains(response, 'data-tour="home"')
        self.assertContains(response, 'Your practice space</h1>')
        self.assertNotContains(response, 'Ready when you are')
        self.assertContains(response, '<noscript>')
        policy = response.headers.get('Content-Security-Policy', '')
        self.assertIn("script-src 'self'", policy)
        self.assertIn("style-src 'self'", policy)

        response = self.client.post(
            reverse('tour-update'),
            {
                'version': TOUR_VERSION,
                'action': 'start',
                'step': '1',
                'from_step': '0',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        progress = TourProgress.objects.get(user=user)
        self.assertEqual(progress.status, TourProgress.Status.IN_PROGRESS)
        self.assertEqual(progress.current_step, 1)

        response = self.client.post(
            reverse('tour-update'),
            {
                'version': TOUR_VERSION,
                'action': 'progress',
                'step': '0',
                'from_step': '1',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        progress.refresh_from_db()
        self.assertEqual(progress.current_step, 0)

        response = self.client.post(
            reverse('tour-update'),
            {
                'version': TOUR_VERSION,
                'action': 'progress',
                'step': '1',
                'from_step': '0',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            reverse('tour-update'),
            {
                'version': TOUR_VERSION,
                'action': 'progress',
                'step': '2',
                'from_step': '1',
            },
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        progress.refresh_from_db()
        self.assertEqual(progress.current_step, 2)
        response = self.client.get(reverse('game:player-home'))
        self.assertContains(response, '"step": 2')

        progress.current_step = 3
        progress.save(update_fields=('current_step', 'updated_at'))
        response = self.client.get(reverse('learn:paths'))
        self.assertContains(response, 'id="clickwise-tour"')
        self.assertContains(response, 'htmx.min.js')
        self.assertContains(response, 'js/htmx-config.js')
        self.assertContains(response, 'js/tour.js')

    def test_skip_and_replay_are_persisted(self):
        user = User.objects.create_user(username='replay-learner', password='safe-test-password')
        self.client.force_login(user)
        response = self.client.post(
            reverse('tour-update'),
            {'version': TOUR_VERSION, 'action': 'skip'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        progress = TourProgress.objects.get(user=user)
        self.assertEqual(progress.status, TourProgress.Status.SKIPPED)

        response = self.client.post(reverse('tour-replay'))
        self.assertRedirects(response, reverse('home'))
        progress.refresh_from_db()
        self.assertEqual(progress.status, TourProgress.Status.IN_PROGRESS)
        self.assertEqual(progress.current_step, 0)
        self.assertIsNone(progress.completed_at)

    def test_user_cannot_change_another_users_progress(self):
        first = User.objects.create_user(username='first-learner', password='safe-test-password')
        second = User.objects.create_user(username='second-learner', password='safe-test-password')
        self.client.force_login(first)
        response = self.client.post(
            reverse('tour-update'),
            {'version': TOUR_VERSION, 'action': 'skip', 'user_id': str(second.pk)},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TourProgress.objects.get(user=first).status, TourProgress.Status.SKIPPED)
        self.assertEqual(TourProgress.objects.get(user=second).status, TourProgress.Status.NOT_STARTED)

    def test_update_endpoint_requires_csrf_and_is_rate_limited(self):
        user = User.objects.create_user(username='protected-learner', password='safe-test-password')
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(user)
        response = csrf_client.post(
            reverse('tour-update'),
            {'version': TOUR_VERSION, 'action': 'skip'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_login(user)
        with patch('accounts.views._tour_rate_limited', return_value=True):
            response = self.client.post(
                reverse('tour-update'),
                {'version': TOUR_VERSION, 'action': 'skip'},
                HTTP_HX_REQUEST='true',
            )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(TourProgress.objects.get(user=user).status, TourProgress.Status.NOT_STARTED)

    def test_server_rejects_invalid_steps_and_stale_second_tab_updates(self):
        user = User.objects.create_user(username='step-learner', password='safe-test-password')
        self.client.force_login(user)
        response = self.client.post(
            reverse('tour-update'),
            {'version': TOUR_VERSION, 'action': 'start', 'step': '1', 'from_step': '0'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            reverse('tour-update'),
            {'version': TOUR_VERSION, 'action': 'progress', 'step': '7', 'from_step': '1'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            reverse('tour-update'),
            {'version': TOUR_VERSION, 'action': 'progress', 'step': '2', 'from_step': '0'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 409)

    def test_role_config_skips_team_step_for_joined_participants_and_limits_library(self):
        participant = User.objects.create_user(username='participant', password='safe-test-password')
        joined_steps = tour_steps(participant, has_team=True)
        unjoined_steps = tour_steps(participant, has_team=False)
        self.assertFalse(any(step.get('target') == 'team-code' for step in joined_steps))
        self.assertTrue(any(step.get('target') == 'team-code' for step in unjoined_steps))

        staff = User.objects.create_user(username='workspace-admin', password='safe-test-password', is_staff=True)
        superuser = User.objects.create_superuser(username='site-admin', password='safe-test-password')
        self.assertFalse(any(step.get('target') == 'admin-library' for step in tour_steps(staff)))
        self.assertTrue(any(step.get('target') == 'admin-library' for step in tour_steps(superuser)))

    def test_js_uses_text_content_and_skips_missing_targets(self):
        script = (settings.BASE_DIR / 'static' / 'js' / 'tour.js').read_text(encoding='utf-8')
        self.assertIn('if (step.target && !target)', script)
        self.assertIn('welcomeCopy.textContent =', script)
        self.assertIn('if (index > 0) actions.append(makeButton("Back", "tour-back"))', script)
        self.assertIn('event.key === "ArrowLeft" && index > 0', script)
        self.assertIn('button.dataset.action = action;', script)
        self.assertIn('button.setAttribute(`data-${action}`, "");', script)

    def test_optional_middle_name_is_saved_as_blank(self):
        data = self.signup_data(middle_name='')
        response = self.client.post(reverse('signup'), data)

        self.assertRedirects(response, reverse('signup'), fetch_redirect_response=False)
        user = User.objects.get(username='avery.lee_7')
        self.assertEqual(UserProfile.objects.get(user=user).middle_name, '')

    def test_username_is_unique_without_case_sensitivity(self):
        User.objects.create_user(username='Avery.Lee_7', password='River!Cedar_927')

        duplicate_response = self.client.post(
            reverse('signup'),
            self.signup_data(username='avery.lee_7'),
        )

        self.assertRedirects(duplicate_response, reverse('signup'), fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 1)

        fresh_client = Client()
        accepted_response = fresh_client.post(
            reverse('signup'),
            self.signup_data(username='another.learner'),
        )
        self.assertEqual(duplicate_response.status_code, accepted_response.status_code)
        self.assertEqual(duplicate_response['Location'], accepted_response['Location'])
        duplicate_landing = self.client.get(duplicate_response['Location'])
        accepted_landing = fresh_client.get(accepted_response['Location'])
        message = 'If your sign-up details were accepted, you can sign in now.'
        self.assertContains(duplicate_landing, message)
        self.assertContains(accepted_landing, message)
        self.assertEqual(User.objects.count(), 2)

    def test_password_confirmation_is_validated_on_the_server(self):
        response = self.client.post(
            reverse('signup'),
            self.signup_data(password2='Other!Password_927'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertEqual(User.objects.count(), 0)

    def test_login_accepts_normalized_username(self):
        signup_response = self.client.post(reverse('signup'), self.signup_data())
        self.assertRedirects(signup_response, reverse('signup'), fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

        response = self.client.post(
            reverse('login'),
            {'username': 'AVERY.LEE_7', 'password': 'River!Cedar_927'},
        )

        self.assertRedirects(response, reverse('home'))

    def test_login_accepts_email_used_as_admin_username(self):
        email = 'admin@clickwise.test'
        self.assertContains(self.client.get(reverse('login')), 'Username or email')
        User.objects.create_superuser(
            username=email,
            email=email,
            password='test-only-password',
        )

        response = self.client.post(
            reverse('login'),
            {'username': email.upper(), 'password': 'test-only-password'},
        )

        self.assertRedirects(response, reverse('game:dashboard'), fetch_redirect_response=False)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_login_accepts_email_when_username_is_different(self):
        User.objects.create_user(
            username='workspace_admin',
            email='admin@clickwise.test',
            password='test-only-password',
            is_staff=True,
        )

        response = self.client.post(
            reverse('login'),
            {'username': ' ADMIN@CLICKWISE.TEST ', 'password': 'test-only-password'},
        )

        self.assertRedirects(response, reverse('game:dashboard'), fetch_redirect_response=False)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_login_rejects_an_ambiguous_email(self):
        User.objects.create_user(
            username='workspace_admin_one',
            email='admin@clickwise.test',
            password='test-only-password',
        )
        User.objects.create_user(
            username='workspace_admin_two',
            email='admin@clickwise.test',
            password='test-only-password',
        )

        response = self.client.post(
            reverse('login'),
            {'username': 'admin@clickwise.test', 'password': 'test-only-password'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.session.get('_auth_user_id'))


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='password_reset_user',
            email='reset-user@example.test',
            password='Original!Password_947',
        )

    def test_password_reset_sends_a_single_use_link_and_changes_password(self):
        response = self.client.post(reverse('password_reset'), {
            'email': self.user.email,
        })

        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('reset-user@example.test', mail.outbox[0].to)

        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        token_match = re.search(rf'/reset/{re.escape(uid)}/([^/\s]+)', mail.outbox[0].body)
        self.assertIsNotNone(token_match)
        token = token_match.group(1)
        original_confirm_url = reverse('password_reset_confirm', kwargs={
            'uidb64': uid,
            'token': token,
        })
        token_response = self.client.get(original_confirm_url)
        self.assertEqual(token_response.status_code, 302)
        confirm_url = token_response['Location']
        self.assertEqual(self.client.get(confirm_url).status_code, 200)

        response = self.client.post(confirm_url, {
            'new_password1': 'Maple!Orbit_7268',
            'new_password2': 'Maple!Orbit_7268',
        })
        self.assertRedirects(response, reverse('password_reset_complete'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Maple!Orbit_7268'))

        stale_link = self.client.get(original_confirm_url, follow=True)
        self.assertContains(stale_link, 'This reset link can’t be used')

    def test_known_and_unknown_addresses_get_the_same_confirmation_response(self):
        known = self.client.post(reverse('password_reset'), {
            'email': self.user.email,
        })
        unknown = self.client.post(reverse('password_reset'), {
            'email': 'not-registered@example.test',
        })

        self.assertEqual(known.status_code, unknown.status_code)
        self.assertEqual(known['Location'], unknown['Location'])
        self.assertEqual(len(mail.outbox), 1)

    def test_password_reset_form_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse('password_reset'))
        response = client.post(reverse('password_reset'), {
            'email': self.user.email,
        })
        self.assertEqual(response.status_code, 403)

    def test_password_reset_requests_are_rate_limited(self):
        client = Client(REMOTE_ADDR='198.51.100.174')
        with patch.object(ClickwisePasswordResetView, 'rate_limit', 1):
            first = client.post(reverse('password_reset'), {
                'email': 'not-registered@example.test',
            })
            second = client.post(reverse('password_reset'), {
                'email': 'another-address@example.test',
            })
        self.assertEqual(first.status_code, 302)
        self.assertEqual(second.status_code, 429)
