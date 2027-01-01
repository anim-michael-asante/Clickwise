import os
import sys
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

import manage


class RunserverConfigurationTests(TestCase):
    def test_runserver_forces_development_mode(self):
        with (
            patch.dict(os.environ, {'DJANGO_DEBUG': 'false'}),
            patch.object(sys, 'argv', ['manage.py', 'runserver']),
            patch('django.core.management.execute_from_command_line') as execute,
        ):
            manage.main()

            self.assertEqual(os.environ['DJANGO_DEBUG'], 'true')
            execute.assert_called_once_with([
                'manage.py',
                'runserver',
                'localhost:8000',
            ])


class SecurityConfigurationTests(TestCase):
    def test_hsts_subdomain_coverage_is_enabled(self):
        self.assertTrue(settings.SECURE_HSTS_INCLUDE_SUBDOMAINS)


class AuthPageRouteTests(TestCase):
    def test_home_redirects_to_sign_up(self):
        response = self.client.get(reverse('home'))

        self.assertRedirects(response, reverse('signup'))

    def test_sign_up_without_trailing_slash_redirects(self):
        response = self.client.get('/sign-up')

        self.assertRedirects(response, reverse('signup'), status_code=301)

    def test_auth_pages_render_their_forms_and_assets(self):
        for route_name, heading in (
            ('signup', 'Create your account'),
            ('login', 'Welcome back'),
            ('password_reset', 'Reset your password'),
        ):
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, heading)
                self.assertContains(response, '/static/auth/auth.css')
                self.assertContains(response, '/static/auth/auth.js')
                if route_name == 'password_reset':
                    self.assertContains(response, 'class="submit-button" type="submit"')
                    self.assertContains(response, 'name="csrfmiddlewaretoken"')
                else:
                    self.assertContains(response, 'method="post"')
                    self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_sign_up_page_includes_password_confirmation_and_policy_links(self):
        response = self.client.get(reverse('signup'))

        self.assertContains(response, 'id="id_password2"')
        self.assertContains(response, 'name="middle_name"')
        self.assertContains(response, 'Terms and Conditions')
        self.assertContains(response, 'Cookies Policy')
        self.assertContains(response, 'Usage Policy')

    def test_login_uses_signup_page_layout_and_branding(self):
        response = self.client.get(reverse('login'))

        self.assertContains(response, 'class="auth-layout signup-layout login-layout"')
        self.assertContains(response, 'class="login-hero signup-hero"')
        self.assertContains(response, 'class="auth-content signup-content"')
        self.assertContains(response, 'class="brand"')
        self.assertContains(response, 'Terms and Conditions')
        self.assertContains(response, 'Cookies Policy')
        self.assertContains(response, 'Usage Policy')

    def test_signup_and_login_use_stable_hero_messages(self):
        expected_copy = {
            'signup': 'Create your account',
            'login': 'Welcome back',
        }
        for route_name, copy in expected_copy.items():
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))

                self.assertContains(response, copy)
                self.assertNotContains(response, 'data-hero-rotator')
                self.assertNotContains(response, 'data-hero-step')

    def test_login_rejects_post_without_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse('login'), {
            'username': 'avery_lee',
            'password': 'River!Cedar_927',
        })

        self.assertEqual(response.status_code, 403)

    @override_settings(AXES_FAILURE_LIMIT=2)
    def test_login_locks_out_repeated_failed_attempts(self):
        response = self.client.post(reverse('login'), {
            'username': 'avery_lee',
            'password': 'incorrect-password',
        })
        self.assertEqual(response.status_code, 200)

        response = self.client.post(reverse('login'), {
            'username': 'avery_lee',
            'password': 'incorrect-password',
        })
        self.assertEqual(response.status_code, 429)

    def test_signup_rejects_post_without_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse('signup'), {
            'first_name': 'Avery',
            'last_name': 'Lee',
            'username': 'avery_lee',
            'email': 'avery@example.test',
            'password1': 'River!Cedar_927',
            'password2': 'River!Cedar_927',
        })

        self.assertEqual(response.status_code, 403)
        self.assertFalse(get_user_model().objects.filter(username='avery_lee').exists())


class BrandedNotFoundTests(TestCase):
    def test_unmatched_url_uses_branded_not_found_page(self):
        for debug in (True, False):
            with self.subTest(debug=debug), override_settings(DEBUG=debug):
                response = self.client.get('/login/da')

                self.assertEqual(response.status_code, 404)
                self.assertContains(
                    response,
                    'We can’t find that page',
                    status_code=404,
                )
                self.assertContains(
                    response,
                    '/static/images/mascot/click-wise-thumbnail-transparent.png',
                    status_code=404,
                )
