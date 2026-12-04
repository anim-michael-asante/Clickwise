from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .views import staff_required
from .models import (
    AttemptRedFlag,
    Organization,
    OrganizationMembership,
    Plan,
    RedFlag,
    Scenario,
    ScenarioAttempt,
    ScenarioCategory,
    ScenarioRedFlag,
    Team,
    TeamMembership,
    TrainingRound,
)


class NormalizedTrainingDataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.admin = user_model.objects.create_user(
            username='workspace_admin',
            password='test-only-password',
        )
        cls.plan = Plan.objects.get(code='free')
        cls.organization = Organization.objects.create(
            name='Northwind Security Team',
            plan=cls.plan,
            created_by=cls.admin,
        )
        cls.other_organization = Organization.objects.create(
            name='Contoso Security Team',
            plan=cls.plan,
            created_by=cls.admin,
        )
        cls.membership = OrganizationMembership.objects.create(
            organization=cls.organization,
            user=cls.admin,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        cls.other_membership = OrganizationMembership.objects.create(
            organization=cls.other_organization,
            user=cls.admin,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        cls.category = ScenarioCategory.objects.create(
            organization=cls.organization,
            name='Delivery',
        )
        cls.other_category = ScenarioCategory.objects.create(
            organization=cls.other_organization,
            name='Delivery',
        )
        cls.scenario = Scenario.objects.create(
            organization=cls.organization,
            category=cls.category,
            created_by=cls.admin,
            title='Delivery update',
            kind=Scenario.Kind.PHISHING,
        )
        cls.other_scenario = Scenario.objects.create(
            organization=cls.other_organization,
            category=cls.other_category,
            created_by=cls.admin,
            title='Other delivery update',
            kind=Scenario.Kind.LEGITIMATE,
        )
        cls.training_round = TrainingRound.objects.create(
            membership=cls.membership,
            round_number=1,
        )
        cls.attempt = ScenarioAttempt.objects.create(
            training_round=cls.training_round,
            scenario=cls.scenario,
            answer=ScenarioAttempt.Answer.PHISHING,
            response_time_ms=12000,
        )

    def test_only_real_plan_configuration_is_seeded(self):
        self.assertEqual(self.plan.seat_limit, 50)
        self.assertEqual(Organization.objects.count(), 2)

    def test_database_constraint_prevents_duplicate_memberships(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                OrganizationMembership.objects.create(
                    organization=self.organization,
                    user=self.admin,
                    role=OrganizationMembership.Role.ADMIN,
                )

    def test_team_membership_cannot_cross_organization_boundary(self):
        team = Team.objects.create(
            organization=self.other_organization,
            name='Other team',
        )
        assignment = TeamMembership(
            team=team,
            membership=self.membership,
        )

        with self.assertRaises(ValidationError):
            assignment.full_clean()

    def test_scenario_category_must_belong_to_same_organization(self):
        scenario = Scenario(
            organization=self.organization,
            category=self.other_category,
            created_by=self.admin,
            title='Invalid category assignment',
            kind=Scenario.Kind.PHISHING,
        )

        with self.assertRaises(ValidationError):
            scenario.full_clean()

    def test_training_round_cannot_attempt_another_organizations_scenario(self):
        attempt = ScenarioAttempt(
            training_round=self.training_round,
            scenario=self.other_scenario,
            answer=ScenarioAttempt.Answer.LEGITIMATE,
            response_time_ms=10000,
        )

        with self.assertRaises(ValidationError):
            attempt.full_clean()

    def test_attempt_flag_must_belong_to_attempted_scenario(self):
        red_flag = RedFlag.objects.create(
            code='unexpected-urgency',
            label='Unexpected urgency',
        )
        scenario_flag = ScenarioRedFlag.objects.create(
            scenario=self.other_scenario,
            red_flag=red_flag,
        )
        outcome = AttemptRedFlag(
            attempt=self.attempt,
            scenario_red_flag=scenario_flag,
            detected=False,
        )

        with self.assertRaises(ValidationError):
            outcome.full_clean()

    def test_attempt_correctness_is_derived_from_the_scenario(self):
        self.assertTrue(self.attempt.was_correct)
        self.attempt.answer = ScenarioAttempt.Answer.LEGITIMATE
        self.assertFalse(self.attempt.was_correct)

    def test_scenario_kind_cannot_change_after_play(self):
        self.scenario.kind = Scenario.Kind.LEGITIMATE

        with self.assertRaises(ValidationError):
            self.scenario.full_clean()


class DashboardStaffAccessTests(TestCase):
    def test_anonymous_user_is_redirected_to_login(self):
        def protected_view(request):
            return HttpResponse('ok')

        request = RequestFactory().get('/')
        request.user = AnonymousUser()

        response = staff_required(protected_view)(request)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('/login/'))

    def test_non_staff_user_is_denied(self):
        user = get_user_model().objects.create_user(
            username='regular_user',
            password='test-only-password',
        )

        def protected_view(request):
            return HttpResponse('ok')

        request = RequestFactory().get('/')
        request.user = user

        with self.assertRaises(PermissionDenied):
            staff_required(protected_view)(request)

    def test_staff_user_is_allowed(self):
        user = get_user_model().objects.create_user(
            username='staff_user',
            password='test-only-password',
            is_staff=True,
        )

        def protected_view(request):
            return HttpResponse('ok')

        request = RequestFactory().get('/')
        request.user = user

        response = staff_required(protected_view)(request)

        self.assertEqual(response.status_code, 200)


class DashboardDataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.admin = user_model.objects.create_user(
            username='dashboard_admin',
            password='test-only-password',
            is_staff=True,
        )
        cls.plan = Plan.objects.get(code='free')
        cls.organization = Organization.objects.create(
            name='Alpha Workspace',
            plan=cls.plan,
            created_by=cls.admin,
        )
        OrganizationMembership.objects.create(
            organization=cls.organization,
            user=cls.admin,
            role=OrganizationMembership.Role.ADMIN,
        )
        cls.participant = user_model.objects.create_user(
            username='dashboard_participant',
            password='test-only-password',
            first_name='Taylor',
            last_name='Participant',
        )
        cls.participant_membership = OrganizationMembership.objects.create(
            organization=cls.organization,
            user=cls.participant,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        phishing_category = ScenarioCategory.objects.create(
            organization=cls.organization,
            name='Delivery',
        )
        legitimate_category = ScenarioCategory.objects.create(
            organization=cls.organization,
            name='Human resources',
        )
        cls.phishing_scenario = Scenario.objects.create(
            organization=cls.organization,
            category=phishing_category,
            title='Delivery update',
            kind=Scenario.Kind.PHISHING,
            status=Scenario.Status.LIVE,
        )
        cls.legitimate_scenario = Scenario.objects.create(
            organization=cls.organization,
            category=legitimate_category,
            title='Payslip available',
            kind=Scenario.Kind.LEGITIMATE,
            status=Scenario.Status.REVIEW,
        )
        training_round = TrainingRound.objects.create(
            membership=cls.participant_membership,
            round_number=14,
        )
        training_round.status = TrainingRound.Status.COMPLETED
        training_round.completed_at = timezone.now()
        training_round.save(update_fields=('status', 'completed_at'))
        cls.correct_attempt = ScenarioAttempt.objects.create(
            training_round=training_round,
            scenario=cls.phishing_scenario,
            answer=ScenarioAttempt.Answer.PHISHING,
            response_time_ms=38000,
        )
        cls.missed_attempt = ScenarioAttempt.objects.create(
            training_round=training_round,
            scenario=cls.legitimate_scenario,
            answer=ScenarioAttempt.Answer.PHISHING,
            response_time_ms=52000,
        )
        red_flag = RedFlag.objects.create(
            code='dashboard-sender-domain',
            label='Sender domain',
        )
        scenario_flag = ScenarioRedFlag.objects.create(
            scenario=cls.phishing_scenario,
            red_flag=red_flag,
        )
        AttemptRedFlag.objects.create(
            attempt=cls.correct_attempt,
            scenario_red_flag=scenario_flag,
            detected=False,
        )

        other_organization = Organization.objects.create(
            name='Other Workspace',
            plan=cls.plan,
            created_by=cls.admin,
        )
        other_category = ScenarioCategory.objects.create(
            organization=other_organization,
            name='Other',
        )
        Scenario.objects.create(
            organization=other_organization,
            category=other_category,
            title='Private scenario',
            kind=Scenario.Kind.PHISHING,
        )

    def test_dashboard_uses_only_the_admins_workspace_records(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse('game:dashboard'))

        self.assertEqual(response.status_code, 200)
        stats = response.context['stats']
        self.assertEqual(stats['participants'], 1)
        self.assertEqual(stats['participants_added'], 1)
        self.assertEqual(stats['scenarios'], 2)
        self.assertEqual(stats['phishing_scenarios'], 1)
        self.assertEqual(stats['legitimate_scenarios'], 1)
        self.assertEqual(stats['rounds'], 1)
        self.assertEqual(stats['correct'], 1)
        self.assertEqual(stats['missed'], 1)
        self.assertEqual(stats['seats_used'], 2)
        self.assertCountEqual(
            [scenario['title'] for scenario in response.context['dashboard_data']['scenarios']],
            ['Payslip available', 'Delivery update'],
        )
        self.assertNotContains(response, 'Private scenario')
        self.assertNotContains(response, 'Sample data')

    def test_staff_without_an_admin_workspace_sees_real_empty_states(self):
        user = get_user_model().objects.create_user(
            username='unassigned_staff',
            password='test-only-password',
            is_staff=True,
        )
        self.client.force_login(user)

        response = self.client.get(reverse('game:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['stats']['participants'], 0)
        self.assertEqual(response.context['stats']['scenarios'], 0)
        self.assertEqual(response.context['dashboard_data']['scenarios'], [])
        self.assertContains(response, 'No scenarios in this view')

    def test_dashboard_denies_authenticated_non_staff_users(self):
        user = get_user_model().objects.create_user(
            username='dashboard_regular_user',
            password='test-only-password',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('game:dashboard'))

        self.assertEqual(response.status_code, 403)
