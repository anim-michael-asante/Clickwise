from pathlib import Path
from unittest.mock import patch
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from learn.models import EmailLab, LabAttempt
from maintenance.models import MaintenanceWindow
from maintenance.services import invalidate_window_cache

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
            user=cls.admin,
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
            user=self.admin,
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


class ParticipantPointsTests(TestCase):
    def test_participants_page_includes_organization_scoped_lab_points(self):
        user_model = get_user_model()
        admin = user_model.objects.create_user(
            username='points_admin',
            password='test-only-password',
            is_staff=True,
        )
        participant = user_model.objects.create_user(
            username='points_participant',
            password='test-only-password',
        )
        plan = Plan.objects.get(code='free')
        organization = Organization.objects.create(
            name='Points Workspace',
            plan=plan,
            created_by=admin,
        )
        other_organization = Organization.objects.create(
            name='Other Points Workspace',
            plan=plan,
            created_by=admin,
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=admin,
            role=OrganizationMembership.Role.ADMIN,
        )
        membership = OrganizationMembership.objects.create(
            organization=organization,
            user=participant,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        category = ScenarioCategory.objects.create(
            organization=organization,
            name='Practice',
        )
        scenario = Scenario.objects.create(
            organization=organization,
            category=category,
            created_by=admin,
            title='Correct practice answer',
            kind=Scenario.Kind.PHISHING,
        )
        training_round = TrainingRound.objects.create(
            membership=membership,
            round_number=1,
        )
        ScenarioAttempt.objects.create(
            training_round=training_round,
            user=participant,
            scenario=scenario,
            answer=ScenarioAttempt.Answer.PHISHING,
            response_time_ms=1000,
        )
        lab = EmailLab.objects.create(
            slug='points-workspace-lab',
            title='Points workspace lab',
            difficulty=EmailLab.Difficulty.EASY,
            is_phishing=True,
            category='Account notices',
            sender_name='Support team',
            sender_email='support@example.test',
            subject='Review your account',
            body_html='<p>Review the message.</p>',
            correct_verdict='phishing',
            explanation='Check the sender.',
            safe_action='Verify through a trusted channel.',
        )
        other_lab = EmailLab.objects.create(
            slug='other-points-workspace-lab',
            title='Other points workspace lab',
            difficulty=EmailLab.Difficulty.EASY,
            is_phishing=True,
            category='Account notices',
            sender_name='Support team',
            sender_email='support@example.test',
            subject='Review your account',
            body_html='<p>Review the message.</p>',
            correct_verdict='phishing',
            explanation='Check the sender.',
            safe_action='Verify through a trusted channel.',
        )
        LabAttempt.objects.create(
            user=participant,
            lab=lab,
            organization=organization,
            score=12,
            status=LabAttempt.Status.COMPLETED,
            is_scored=True,
        )
        LabAttempt.objects.create(
            user=participant,
            lab=other_lab,
            organization=other_organization,
            score=50,
            status=LabAttempt.Status.COMPLETED,
            is_scored=True,
        )
        self.client.force_login(admin)

        response = self.client.get(reverse('game:participants'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['participant_rows'][0]['points'], 13)
        self.assertContains(response, 'correct practice answers and points earned in completed labs')


class ParticipantPracticeFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.player = user_model.objects.create_user(username='player_one', password='test-only-password')
        cls.other_player = user_model.objects.create_user(username='player_two', password='test-only-password')
        cls.plan = Plan.objects.get(code='free')
        cls.organization = Organization.objects.create(name='Practice Workspace', plan=cls.plan)
        cls.membership = OrganizationMembership.objects.create(
            organization=cls.organization, user=cls.player,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        cls.category = ScenarioCategory.objects.create(organization=cls.organization, name='Practice')
        cls.scenarios = [Scenario.objects.create(
            organization=cls.organization, category=cls.category,
            title=f'Practice email {index}', sender_name='Practice sender',
            sender_address='sender@example.test', subject='A practice message',
            body='Review the details.', link_text='Review',
            link_url='https://example.test/review', explanation='Check the sender.',
            kind=kind, status=Scenario.Status.LIVE,
        ) for index, kind in enumerate((Scenario.Kind.PHISHING, Scenario.Kind.LEGITIMATE), start=1)]

    def setUp(self):
        self.client.force_login(self.player)

    def _start_round(self):
        response = self.client.post(reverse('game:player-start-round'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Practice sender')
        return response

    def test_round_serves_server_selected_scenario_without_answer_key_or_real_link(self):
        response = self._start_round()
        self.assertNotContains(response, 'is_phishing')
        self.assertNotContains(response, 'phishing</td>')
        self.assertNotContains(response, 'href="https://example.test/review"')
        self.assertContains(response, 'data-real-url="https://example.test/review"')

    def test_starting_again_reuses_the_existing_round_and_scenario_selection(self):
        for index in range(3, 12):
            Scenario.objects.create(
                organization=self.organization,
                category=self.category,
                title=f'Practice email {index}',
                sender_name='Practice sender',
                kind=Scenario.Kind.PHISHING,
                status=Scenario.Status.LIVE,
            )

        shuffle_calls = []

        class OrderedRandom:
            def shuffle(self, items):
                shuffle_calls.append(True)
                if len(shuffle_calls) > 1:
                    items.reverse()

        with patch('game.views.secrets.SystemRandom', OrderedRandom):
            self._start_round()
            first_state = dict(self.client.session['player_round'])
            session = self.client.session
            session.pop('player_round')
            session.save()

            response = self._start_round()
            second_state = dict(self.client.session['player_round'])

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(shuffle_calls), 1)
        self.assertEqual(
            TrainingRound.objects.filter(membership=self.membership).count(),
            1,
        )
        self.assertEqual(first_state['round_id'], second_state['round_id'])
        self.assertEqual(first_state['scenario_ids'], second_state['scenario_ids'])
        self.assertEqual(
            TrainingRound.objects.get(pk=first_state['round_id']).scenarios.count(),
            10,
        )

    def test_existing_session_selection_is_backfilled_after_upgrade(self):
        training_round = TrainingRound.objects.create(
            membership=self.membership,
            round_number=1,
        )
        scenario_ids = [scenario.pk for scenario in self.scenarios]
        session = self.client.session
        session['player_round'] = {
            'round_id': training_round.pk,
            'scenario_ids': scenario_ids,
            'index': 0,
            'shown_at': timezone.now().isoformat(),
        }
        session.save()

        response = self.client.post(reverse('game:player-start-round'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            TrainingRound.objects.filter(membership=self.membership).count(),
            1,
        )
        self.assertEqual(
            list(training_round.scenario_assignments.order_by('position').values_list('scenario_id', flat=True)),
            scenario_ids,
        )

    def test_answer_tampering_cannot_select_scenario_and_replay_cannot_score_twice(self):
        self._start_round()
        state = self.client.session['player_round']
        chosen = state['scenario_ids'][0]
        other_id = next(s.pk for s in self.scenarios if s.pk != chosen)
        answer = Scenario.objects.get(pk=chosen).kind
        response = self.client.post(reverse('game:player-answer'), {
            'answer': answer, 'scenario_id': other_id,
        })
        self.assertEqual(response.status_code, 200)
        attempt = ScenarioAttempt.objects.get(user=self.player)
        self.assertEqual(attempt.scenario_id, chosen)
        self.assertContains(response, 'Why it matters')
        replay = self.client.post(reverse('game:player-answer'), {'answer': answer})
        self.assertEqual(replay.status_code, 409)
        self.assertEqual(ScenarioAttempt.objects.filter(user=self.player).count(), 1)

    def test_another_user_cannot_access_the_round_from_a_copied_round_identifier(self):
        self._start_round()
        copied_round_state = self.client.session['player_round']
        other_client = self.client_class()
        other_client.force_login(self.other_player)
        other_client.session['player_round'] = copied_round_state
        other_client.session.save()
        response = other_client.get(reverse('game:player-current'))
        self.assertContains(response, 'Join a workspace team')
        self.assertNotContains(response, 'Practice sender')

    def test_same_scenario_cannot_be_attempted_in_a_later_round(self):
        self._start_round()
        state = self.client.session['player_round']
        scenario = Scenario.objects.get(pk=state['scenario_ids'][0])
        TrainingRound.objects.filter(pk=state['round_id']).update(
            status=TrainingRound.Status.ABANDONED,
        )
        training_round = TrainingRound.objects.create(membership=self.membership, round_number=99)
        ScenarioAttempt.objects.create(
            training_round=training_round, user=self.player, scenario=scenario,
            answer=scenario.kind, response_time_ms=0,
        )
        self.client.session.pop('player_round', None)
        self._start_round()
        self.assertNotEqual(self.client.session['player_round']['scenario_ids'][0], scenario.pk)

    def test_league_table_is_paginated_and_marks_the_signed_in_player(self):
        team = Team.objects.create(organization=self.organization, name='Practice team')
        TeamMembership.objects.create(team=team, membership=self.membership)
        user_model = get_user_model()
        for index in range(25):
            user = user_model.objects.create_user(
                username=f'league_member_{index:02d}', password='test-only-password',
            )
            membership = OrganizationMembership.objects.create(
                organization=self.organization,
                user=user,
                role=OrganizationMembership.Role.PARTICIPANT,
            )
            TeamMembership.objects.create(team=team, membership=membership)

        first_page = self.client.get(reverse('game:player-league-page'), {'period': 'all'})
        second_page = self.client.get(
            reverse('game:player-league-page'), {'period': 'all', 'page': 2},
        )

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(first_page.context['leaderboard_page'].paginator.count, 26)
        self.assertEqual(len(first_page.context['leaderboard_page']), 25)
        self.assertEqual(len(second_page.context['leaderboard_page']), 1)
        self.assertTrue(any(
            row['is_current_user']
            for response in (first_page, second_page)
            for row in response.context['leaderboard_page']
        ))
        self.assertContains(second_page, 'Page 2 of 2')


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
            user=cls.participant,
            scenario=cls.phishing_scenario,
            answer=ScenarioAttempt.Answer.PHISHING,
            response_time_ms=38000,
        )
        cls.missed_attempt = ScenarioAttempt.objects.create(
            training_round=training_round,
            user=cls.participant,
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
        other_participant = user_model.objects.create_user(
            username='other_workspace_participant',
            password='test-only-password',
        )
        OrganizationMembership.objects.create(
            organization=other_organization,
            user=other_participant,
            role=OrganizationMembership.Role.PARTICIPANT,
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

    def setUp(self):
        cache.clear()

    def make_superuser(self):
        self.admin.is_superuser = True
        self.admin.save(update_fields=('is_superuser',))
        self.client.force_login(self.admin)

    def test_workspace_without_teams_has_no_duplicate_empty_league_panel(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('game:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="dashboard-columns"')
        self.assertNotContains(response, 'League table')
        self.assertContains(response, 'Create a team')
        self.assertContains(response, 'app.css?v=dashboard-refresh-4')

    def test_dashboard_header_add_user_action_keeps_both_existing_forms(self):
        get_user_model().objects.create_user(
            username='available_existing_account',
            password='test-only-password',
        )
        self.client.force_login(self.admin)
        response = self.client.get(reverse('game:dashboard'))
        self.assertContains(response, '<summary class="primary-button">Add a new user</summary>')
        self.assertContains(response, 'action="/dashboard/users/create/"')
        self.assertContains(response, 'action="/dashboard/users/attach/"')
        self.assertLess(
            response.content.index(b'class="search-field"'),
            response.content.index(b'<summary class="primary-button">Add a new user</summary>'),
        )

    def test_dashboard_shows_maintenance_banner_only_for_active_or_upcoming(self):
        self.make_superuser()
        dashboard_url = reverse('game:dashboard')
        self.assertNotContains(self.client.get(dashboard_url), 'dashboard-maintenance-banner')

        upcoming_start = timezone.now() + timedelta(hours=2)
        upcoming = MaintenanceWindow.objects.create(
            title='Upcoming service work', message='Scheduled work',
            start_at=upcoming_start, status=MaintenanceWindow.Status.SCHEDULED,
        )
        invalidate_window_cache()
        upcoming_response = self.client.get(dashboard_url)
        self.assertContains(upcoming_response, 'Upcoming maintenance')
        self.assertContains(upcoming_response, upcoming.title)
        self.assertNotContains(upcoming_response, 'End now')

        upcoming.status = MaintenanceWindow.Status.ACTIVE
        upcoming.start_at = timezone.now() - timedelta(minutes=5)
        upcoming.save(update_fields=('status', 'start_at', 'updated_at'))
        invalidate_window_cache()
        active_response = self.client.get(dashboard_url)
        self.assertContains(active_response, 'Maintenance is active')
        self.assertContains(active_response, 'End now')
        self.assertContains(active_response, 'data-confirm-submit="End maintenance now? Participant access will resume immediately."')

    def test_settings_keeps_manage_maintenance_link_for_superusers(self):
        self.make_superuser()
        response = self.client.get(reverse('game:section', args=('settings',)))
        self.assertContains(response, 'Manage maintenance')
        self.assertContains(response, reverse('maintenance:control'))

    def test_recent_activity_marks_incorrect_lab_answers_with_incorrect_text_and_icon(self):
        now = timezone.now()
        for suffix, verdict, score in (('right', 'phishing', 9), ('wrong', 'legitimate', 0)):
            lab = EmailLab.objects.create(
                slug=f'dashboard-outcome-{suffix}', title=f'Outcome {suffix} lab',
                difficulty=EmailLab.Difficulty.EASY, is_phishing=True,
                category='Dashboard outcome', sender_name='Example team',
                sender_email='team@dashboard.test', subject='A test message',
                body_html='<p>Review this fictional message.</p>', correct_verdict='phishing',
                explanation='Check the sender.', safe_action='Use the known service.', is_active=True,
            )
            LabAttempt.objects.create(
                user=self.participant, lab=lab, organization=self.organization,
                verdict=verdict, score=score, status=LabAttempt.Status.COMPLETED,
                completed_at=now, is_scored=True,
            )
        self.client.force_login(self.admin)
        response = self.client.get(reverse('game:dashboard'))
        self.assertContains(response, 'Incorrect · 0 pts')
        self.assertContains(response, 'Correct · 9 pts')
        self.assertContains(response, 'dashboard-activity-mark is-incorrect')
        self.assertContains(response, 'dashboard-activity-mark is-correct')

    def test_dashboard_uses_only_the_admins_workspace_records(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse('game:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '>Scenarios<')
        self.assertNotContains(response, '>Campaigns<')
        self.assertNotContains(response, 'Search scenarios or people')
        stats = response.context['stats']
        self.assertEqual(stats['participants'], 1)
        self.assertEqual(stats['participants_added'], 1)
        self.assertEqual(stats['total_users'], 1)
        self.assertEqual(stats['new_users'], 1)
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
        self.assertContains(response, 'Create a workspace')
        self.assertContains(response, 'class="dashboard-columns"')
        self.assertNotContains(response, 'League table')

    def test_dashboard_lab_stats_use_scored_lab_completions_and_accuracy(self):
        now = timezone.now()
        for suffix, verdict, score in (('correct', 'phishing', 9), ('missed', 'legitimate', 0)):
            lab = EmailLab.objects.create(
                slug=f'dashboard-{suffix}-lab',
                title=f'Dashboard {suffix} lab',
                difficulty=EmailLab.Difficulty.EASY,
                is_phishing=True,
                category='Dashboard test',
                sender_name='Example team',
                sender_email='team@dashboard.test',
                subject='A test message',
                body_html='<p>Review this fictional message.</p>',
                correct_verdict='phishing',
                explanation='Check the sender.',
                safe_action='Use the known service.',
                is_active=True,
            )
            LabAttempt.objects.create(
                user=self.participant,
                lab=lab,
                organization=self.organization,
                verdict=verdict,
                score=score,
                status=LabAttempt.Status.COMPLETED,
                completed_at=now,
                is_scored=True,
            )
        self.client.force_login(self.admin)
        response = self.client.get(reverse('game:dashboard'))
        self.assertEqual(response.context['stats']['lab_completions'], 2)
        self.assertEqual(response.context['stats']['lab_accuracy'], 50.0)
        self.assertContains(response, 'Labs completed')
        self.assertContains(response, '50.0%')
        self.assertContains(response, 'Dashboard correct lab')

    def test_dashboard_layout_stacks_without_overflow_on_smaller_viewports(self):
        stylesheet = Path(__file__).resolve().parents[1] / 'static' / 'css' / 'app.css'
        css = stylesheet.read_text(encoding='utf-8')
        self.assertIn('grid-template-columns: repeat(4, minmax(0, 1fr))', css)
        self.assertIn('@media (max-width: 820px) { .dashboard-columns { grid-template-columns: minmax(0, 1fr); } }', css)
        self.assertIn('@media (max-width: 600px)', css)
        self.assertIn('.dashboard-stat-grid { grid-template-columns: minmax(0, 1fr)', css)
        self.assertIn('grid-template-columns: minmax(0, 1.18fr) minmax(0, 1fr)', css)
        self.assertIn('.dashboard-activity-meta { display: flex', css)

    def test_dashboard_denies_authenticated_non_staff_users(self):
        user = get_user_model().objects.create_user(
            username='dashboard_regular_user',
            password='test-only-password',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('game:dashboard'))

        self.assertEqual(response.status_code, 403)
