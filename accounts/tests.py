import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .views import ClickwisePasswordResetView

from .models import UserProfile

User = get_user_model()


class SignUpTests(TestCase):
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

    def test_signup_creates_user_and_profile_and_authenticates(self):
        response = self.client.post(reverse('signup'), self.signup_data())

        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='avery.lee_7')
        self.assertEqual(user.first_name, 'Avery')
        self.assertEqual(user.last_name, 'Lee')
        self.assertEqual(user.email, 'avery@example.test')
        self.assertTrue(user.check_password('River!Cedar_927'))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(UserProfile.objects.get(user=user).middle_name, 'Morgan')
        self.assertEqual(str(self.client.session['_auth_user_id']), str(user.pk))

    def test_optional_middle_name_is_saved_as_blank(self):
        data = self.signup_data(middle_name='')
        response = self.client.post(reverse('signup'), data)

        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='avery.lee_7')
        self.assertEqual(UserProfile.objects.get(user=user).middle_name, '')

    def test_username_is_unique_without_case_sensitivity(self):
        User.objects.create_user(username='Avery.Lee_7', password='River!Cedar_927')

        response = self.client.post(
            reverse('signup'),
            self.signup_data(username='avery.lee_7'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'That username is already taken.')
        self.assertEqual(User.objects.count(), 1)

    def test_password_confirmation_is_validated_on_the_server(self):
        response = self.client.post(
            reverse('signup'),
            self.signup_data(password2='Other!Password_927'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertEqual(User.objects.count(), 0)

    def test_login_accepts_normalized_username(self):
        response = self.client.post(reverse('signup'), self.signup_data())
        self.assertRedirects(response, reverse('home'))
        self.client.post(reverse('logout'))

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
