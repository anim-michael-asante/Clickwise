from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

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
