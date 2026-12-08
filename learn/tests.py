from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from game.models import (
    Organization,
    OrganizationMembership,
    Plan,
    Scenario,
    ScenarioAttempt,
    ScenarioCategory,
    TrainingRound,
)

from .mock import paths_for_page


class LearningPathPageTests(TestCase):
    def test_anonymous_visitors_are_sent_to_login(self):
        response = self.client.get(reverse('learn:paths'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('learn:paths')}")

    def test_participant_sees_the_mock_paths_and_safe_template(self):
        user = get_user_model().objects.create_user(
            username='learner', password='test-only-password', first_name='Ama', last_name='K.',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('learn:paths'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['paths']), 12)
        self.assertContains(response, 'Learn to Spot Phishing')
        self.assertContains(response, 'Sample data')
        self.assertContains(response, 'Mobile Money Scams')
        self.assertNotContains(response, 'style=')
        self.assertNotContains(response, 'onclick=')
        self.assertNotContains(response, 'onerror=')
        self.assertContains(response, 'aria-current="page"')

    def test_learning_paths_do_not_show_mock_progress(self):
        by_slug = {item['slug']: item for item in paths_for_page()}
        self.assertIsNone(by_slug['phishing-101']['progress'])
        self.assertEqual(by_slug['phishing-101']['status'], 'not-started')
        self.assertEqual(by_slug['mobile-money-scams']['status'], 'not-started')
        self.assertEqual(by_slug['reporting-suspicious-messages']['status'], 'not-started')

    def test_learning_header_shows_the_signed_in_users_real_points_and_streak(self):
        user = get_user_model().objects.create_user(
            username='learner_with_attempt', password='test-only-password',
        )
        organization = Organization.objects.create(
            name='Learning stats workspace', plan=Plan.objects.get(code='free'),
        )
        membership = OrganizationMembership.objects.create(
            organization=organization,
            user=user,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        category = ScenarioCategory.objects.create(
            organization=organization, name='Learning stats category',
        )
        scenario = Scenario.objects.create(
            organization=organization,
            category=category,
            title='Learning stats scenario',
            kind=Scenario.Kind.PHISHING,
            status=Scenario.Status.LIVE,
        )
        training_round = TrainingRound.objects.create(
            membership=membership, round_number=1,
        )
        ScenarioAttempt.objects.create(
            user=user,
            training_round=training_round,
            scenario=scenario,
            answer=Scenario.Kind.PHISHING,
            response_time_ms=500,
        )
        self.client.force_login(user)

        response = self.client.get(reverse('learn:paths'))

        self.assertContains(response, 'aria-label="1 points"')
        self.assertContains(response, 'aria-label="1 day streak"')

    def test_staff_users_are_redirected_to_admin_dashboard(self):
        staff = get_user_model().objects.create_user(
            username='learning_admin', password='test-only-password', is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse('learn:paths'))
        self.assertRedirects(response, reverse('game:dashboard'))

    def test_path_detail_and_placeholder_routes_are_not_dead_links(self):
        user = get_user_model().objects.create_user(username='path_reader', password='test-only-password')
        self.client.force_login(user)
        detail = self.client.get(reverse('learn:path-detail', args=['phishing-101']))
        placeholder = self.client.get(reverse('learn:coming-soon', args=['modules']))
        missing = self.client.get(reverse('learn:path-detail', args=['unknown-path']))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Phishing 101 is coming soon')
        self.assertContains(placeholder, 'Modules is coming soon')
        self.assertEqual(missing.status_code, 404)
