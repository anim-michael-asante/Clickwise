import io
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.test.utils import override_settings
from django.urls import reverse
from django.utils import timezone

from game.models import (
    Organization,
    OrganizationMembership,
    Plan,
    Scenario,
    ScenarioAttempt,
    ScenarioCategory,
    Team,
    TeamMembership,
    TrainingRound,
)
from learn.models import EmailLab, EmailLabRedFlag, LabAttempt, LabFlagOutcome

from .services import (
    get_accuracy_by_difficulty,
    get_accuracy_trend,
    get_attempts_by_lab,
    get_kpi_metrics,
    get_missed_flags,
    get_outcomes,
    get_points_active,
    get_report_tables,
)


class ReportsTestDataMixin:
    def setUp(self):
        super().setUp()
        cache.clear()
        self.plan = Plan.objects.get(code='free')
        self.organization = Organization.objects.create(
            name='North Workspace',
            plan=self.plan,
        )
        self.other_organization = Organization.objects.create(
            name='South Workspace',
            plan=self.plan,
        )
        self.admin = get_user_model().objects.create_user(
            username='reports_admin',
            password='test-only-password',
            is_staff=True,
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.admin,
            role=OrganizationMembership.Role.ADMIN,
        )
        self.participant = get_user_model().objects.create_user(
            username='learner_one',
            password='test-only-password',
        )
        self.participant_membership = OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.participant,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        self.today = timezone.localdate()

    def create_lab(self, slug, difficulty='easy', is_phishing=True):
        return EmailLab.objects.create(
            slug=slug,
            title=slug.replace('-', ' ').title(),
            difficulty=difficulty,
            is_phishing=is_phishing,
            category='Training',
            sender_name='Training Desk',
            sender_email='desk@training.test',
            subject='Review this message',
            body_html='<p>Fictional training message.</p>',
            correct_verdict='phishing' if is_phishing else 'legitimate',
            explanation='Inspect the details.',
            safe_action='Verify through a trusted channel.',
            is_active=True,
        )

    def create_attempt(
        self,
        user,
        organization,
        lab,
        verdict,
        completed_at=None,
        is_scored=True,
    ):
        return LabAttempt.objects.create(
            user=user,
            organization=organization,
            lab=lab,
            status=LabAttempt.Status.COMPLETED,
            verdict=verdict,
            completed_at=completed_at or timezone.now(),
            score=5,
            is_scored=is_scored,
        )

    def create_practice_answer(
        self,
        user=None,
        membership=None,
        organization=None,
        answer=Scenario.Kind.PHISHING,
        title='Practice round scenario',
    ):
        organization = organization or self.organization
        membership = membership or self.participant_membership
        user = user or membership.user
        category, _ = ScenarioCategory.objects.get_or_create(
            organization=organization,
            name='Report practice',
        )
        scenario = Scenario.objects.create(
            organization=organization,
            category=category,
            title=title,
            kind=Scenario.Kind.PHISHING,
            status=Scenario.Status.LIVE,
        )
        training_round = TrainingRound.objects.create(
            membership=membership,
            round_number=1,
        )
        return ScenarioAttempt.objects.create(
            training_round=training_round,
            user=user,
            scenario=scenario,
            answer=answer,
            response_time_ms=1200,
        )

    def metrics_by_key(self, organization_ids, date_from, date_to, **filters):
        result = get_kpi_metrics(organization_ids, date_from, date_to, **filters)
        return {metric['key']: metric for metric in result['metrics']}, result


class ReportsServiceTests(ReportsTestDataMixin, TestCase):
    def test_kpis_count_correct_verdicts_and_phishing_detections(self):
        other_participant = get_user_model().objects.create_user(
            username='learner_two',
            password='test-only-password',
        )
        phishing_a = self.create_lab('phishing-a')
        phishing_b = self.create_lab('phishing-b')
        legitimate = self.create_lab('legitimate-a', is_phishing=False)
        self.create_attempt(self.participant, self.organization, phishing_a, 'phishing')
        self.create_attempt(self.participant, self.organization, legitimate, 'legitimate')
        self.create_attempt(other_participant, self.organization, phishing_b, 'legitimate')
        self.create_attempt(
            other_participant,
            self.other_organization,
            self.create_lab('other-org-lab'),
            'phishing',
        )

        metrics, result = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
        )

        self.assertTrue(result['has_attempts'])
        self.assertEqual(metrics['active_users']['display_value'], '2')
        self.assertEqual(metrics['labs_completed']['display_value'], '3')
        self.assertEqual(metrics['accuracy']['display_value'], '66.7')
        self.assertEqual(metrics['phish_report_rate']['display_value'], '50.0')

    def test_team_and_difficulty_filters_scope_attempts(self):
        other_participant = get_user_model().objects.create_user(
            username='learner_two',
            password='test-only-password',
        )
        team = Team.objects.create(
            organization=self.organization,
            name='Blue Team',
        )
        TeamMembership.objects.create(
            team=team,
            membership=self.participant_membership,
        )
        self.create_attempt(
            self.participant,
            self.organization,
            self.create_lab('easy-a'),
            'phishing',
        )
        self.create_attempt(
            self.participant,
            self.organization,
            self.create_lab('hard-a', difficulty='hard'),
            'phishing',
        )
        self.create_attempt(
            other_participant,
            self.organization,
            self.create_lab('easy-b'),
            'phishing',
        )

        team_metrics, _ = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
            team_id=team.pk,
        )
        random_metrics, _ = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
            difficulty='random',
        )
        hard_metrics, _ = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
            difficulty='hard',
        )

        self.assertEqual(team_metrics['labs_completed']['display_value'], '2')
        self.assertEqual(team_metrics['active_users']['display_value'], '1')
        self.assertEqual(random_metrics['labs_completed']['display_value'], '3')
        self.assertEqual(hard_metrics['labs_completed']['display_value'], '1')

    def test_empty_period_returns_zero_counts_and_unavailable_percentages(self):
        metrics, result = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
            difficulty='hard',
        )

        self.assertFalse(result['has_attempts'])
        self.assertEqual(metrics['active_users']['display_value'], '0')
        self.assertEqual(metrics['labs_completed']['display_value'], '0')
        self.assertEqual(metrics['accuracy']['display_value'], '—')
        self.assertEqual(metrics['phish_report_rate']['display_value'], '—')

    def test_started_lab_counts_as_active_user_without_counting_as_completed(self):
        lab = self.create_lab('started-only')
        LabAttempt.objects.create(
            user=self.participant,
            lab=lab,
            organization=self.organization,
            status=LabAttempt.Status.IN_PROGRESS,
            started_at=timezone.now(),
        )

        metrics, result = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
        )

        self.assertTrue(result['has_attempts'])
        self.assertEqual(metrics['active_users']['display_value'], '1')
        self.assertEqual(metrics['labs_completed']['display_value'], '0')

    def test_practice_round_answers_count_as_real_user_activity(self):
        self.create_practice_answer()

        result = get_kpi_metrics(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
        )
        metrics = {metric['key']: metric for metric in result['metrics']}
        tables = get_report_tables(
            [self.organization.pk],
            self.today - timedelta(days=6),
            self.today,
        )

        self.assertTrue(result['has_attempts'])
        self.assertEqual(metrics['active_users']['display_value'], '1')
        self.assertEqual(metrics['labs_completed']['display_value'], '0')
        self.assertEqual(metrics['accuracy']['display_value'], '100.0')
        self.assertEqual(tables['leaderboard'][0]['points'], 1)
        self.assertEqual(tables['leaderboard'][0]['accuracy'], 100.0)
        self.assertEqual(tables['recent_activity'][0]['action'], 'Answered practice scenario')

    def test_change_compares_the_same_length_previous_period(self):
        self.create_attempt(
            self.participant,
            self.organization,
            self.create_lab('previous-lab'),
            'legitimate',
            completed_at=timezone.now() - timedelta(days=35),
        )
        self.create_attempt(
            self.participant,
            self.organization,
            self.create_lab('current-lab'),
            'phishing',
        )

        metrics, _ = self.metrics_by_key(
            [self.organization.pk],
            self.today - timedelta(days=29),
            self.today,
        )

        self.assertEqual(metrics['labs_completed']['change'], '0 labs')
        self.assertEqual(metrics['labs_completed']['direction'], 'flat')

    def test_saving_an_attempt_invalidates_cached_kpis_after_commit(self):
        date_from = self.today - timedelta(days=6)
        date_to = self.today
        metrics, _ = self.metrics_by_key([self.organization.pk], date_from, date_to)
        self.assertEqual(metrics['labs_completed']['display_value'], '0')

        with self.captureOnCommitCallbacks(execute=True):
            self.create_attempt(
                self.participant,
                self.organization,
                self.create_lab('new-attempt'),
                'phishing',
            )

        metrics, _ = self.metrics_by_key([self.organization.pk], date_from, date_to)
        self.assertEqual(metrics['labs_completed']['display_value'], '1')

    def test_saving_a_practice_answer_invalidates_cached_kpis_after_commit(self):
        date_from = self.today - timedelta(days=6)
        date_to = self.today
        metrics, _ = self.metrics_by_key([self.organization.pk], date_from, date_to)
        self.assertEqual(metrics['active_users']['display_value'], '0')

        with self.captureOnCommitCallbacks(execute=True):
            self.create_practice_answer()

        metrics, _ = self.metrics_by_key([self.organization.pk], date_from, date_to)
        self.assertEqual(metrics['active_users']['display_value'], '1')


class ReportsViewTests(ReportsTestDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.create_attempt(
            self.participant,
            self.organization,
            self.create_lab('north-lab'),
            'phishing',
        )
        second_user = get_user_model().objects.create_user(
            username='south_learner',
            password='test-only-password',
        )
        for slug in ('south-lab-a', 'south-lab-b'):
            self.create_attempt(
                second_user,
                self.other_organization,
                self.create_lab(slug),
                'phishing',
            )

    def test_org_admin_only_sees_their_organization_aggregates(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse('reports:index'))

        self.assertEqual(response.status_code, 200)
        metrics = {metric['key']: metric for metric in response.context['metrics']}
        self.assertEqual(metrics['labs_completed']['display_value'], '1')
        self.assertNotContains(response, 'south_learner')
        self.assertNotContains(response, 'South Workspace')

    def test_org_admin_cannot_submit_an_organization_filter(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('reports:index'),
            {'organization': self.other_organization.pk},
        )

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Unsupported report filter.', status_code=400)

    def test_duplicate_filter_parameters_are_rejected(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('reports:index'),
            {'date_range': ['7', '30'], 'difficulty': 'all'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Use only one value for this filter.', status_code=400)

    def test_htmx_filter_request_returns_the_dashboard_content_partial(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('reports:kpis'),
            {'date_range': '7', 'difficulty': 'all'},
            HTTP_HX_REQUEST='true',
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="reports-dashboard-content"')
        self.assertContains(response, 'id="reports-kpi-region-inner"')
        self.assertContains(response, 'id="reports-attention-heading"')
        self.assertNotContains(response, '<html')

    def test_superuser_can_switch_organization(self):
        superuser = get_user_model().objects.create_superuser(
            username='reports_root',
            email='root@example.test',
            password='test-only-password',
        )
        self.client.force_login(superuser)

        response = self.client.get(
            reverse('reports:index'),
            {'organization': self.other_organization.pk},
        )

        self.assertEqual(response.status_code, 200)
        metrics = {metric['key']: metric for metric in response.context['metrics']}
        self.assertEqual(metrics['labs_completed']['display_value'], '2')
        self.assertContains(response, 'South Workspace')

    def test_report_access_requires_staff_and_active_admin_membership(self):
        regular_user = get_user_model().objects.create_user(
            username='reports_regular',
            password='test-only-password',
        )
        self.client.force_login(regular_user)
        self.assertEqual(self.client.get(reverse('reports:index')).status_code, 403)

        unrelated_staff = get_user_model().objects.create_user(
            username='reports_unassigned_staff',
            password='test-only-password',
            is_staff=True,
        )
        self.client.force_login(unrelated_staff)
        self.assertEqual(self.client.get(reverse('reports:index')).status_code, 403)

    def test_custom_range_requires_valid_start_and_end_dates(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('reports:index'),
            {'date_range': 'custom', 'difficulty': 'all'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Choose a start date.', status_code=400)
        self.assertContains(response, 'aria-invalid="true"', status_code=400)

    def test_empty_period_has_a_friendly_state(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('reports:index'),
            {'difficulty': 'hard'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-empty-message="No completed labs in this period yet."')
        self.assertContains(response, 'No activity in this period yet.')

        chart_response = self.client.get(
            reverse('reports:accuracy-by-difficulty'),
            {'difficulty': 'hard'},
        )
        self.assertEqual(chart_response.status_code, 200)
        self.assertFalse(chart_response.json()['has_data'])

    def test_anonymous_report_access_is_forbidden(self):
        response = self.client.get(reverse('reports:index'))

        self.assertEqual(response.status_code, 403)

    def test_chart_api_is_tenant_scoped_and_omits_personal_data(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse('reports:attempts-by-lab'))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['labels'], ['North Lab'])
        self.assertEqual(sum(payload['datasets'][0]['data']), 1)
        self.assertNotIn('south_learner', response.content.decode())
        self.assertNotIn('South Lab', response.content.decode())

    def test_every_chart_endpoint_returns_descriptive_labels(self):
        self.client.force_login(self.admin)
        endpoints = (
            'accuracy-trend', 'attempts-by-lab', 'missed-flags', 'outcomes',
            'accuracy-by-difficulty', 'points-active',
        )
        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                payload = self.client.get(reverse(f'reports:{endpoint}')).json()
                self.assertTrue(payload['labels'])
                self.assertTrue(all(str(label).strip() for label in payload['labels']))
                self.assertTrue(all(not str(label).isdecimal() for label in payload['labels']))

    def test_count_chart_series_use_integer_values(self):
        self.client.force_login(self.admin)
        for endpoint in ('attempts-by-lab', 'missed-flags', 'outcomes', 'points-active'):
            with self.subTest(endpoint=endpoint):
                payload = self.client.get(reverse(f'reports:{endpoint}')).json()
                for dataset in payload['datasets']:
                    self.assertTrue(all(value is None or isinstance(value, int) for value in dataset['data']))

    def test_outcome_segments_use_the_documented_semantic_palette(self):
        source = (Path(__file__).resolve().parents[1] / 'static' / 'js' / 'reports.js').read_text()
        self.assertIn('backgroundColor = [color("correct"), color("incorrect"), color("sky")]', source)
        self.assertIn('correct: "--color-green"', source)
        self.assertIn('incorrect: "--color-danger"', source)
        self.assertIn('sky: "--color-sky"', source)

    def test_csv_export_is_utf8_bom_and_tenant_scoped(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('reports:export-csv'))
        content = b''.join(response.streaming_content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        self.assertIn(b'North Lab', content)
        self.assertNotIn(b'South Lab', content)

    def test_recent_activity_links_to_scoped_attempt_details(self):
        self.client.force_login(self.admin)
        attempt = LabAttempt.objects.get(organization=self.organization)
        response = self.client.get(reverse('reports:activity-detail', args=['lab', attempt.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'North Lab')
        foreign_attempt = LabAttempt.objects.filter(organization=self.other_organization).first()
        self.assertEqual(
            self.client.get(reverse('reports:activity-detail', args=['lab', foreign_attempt.pk])).status_code,
            404,
        )

    def test_chart_api_rejects_an_unsupported_granularity(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('reports:accuracy-trend'),
            {'granularity': 'hourly'},
        )

        self.assertEqual(response.status_code, 400)

    def test_pdf_export_contains_filtered_report_and_is_tenant_scoped(self):
        self.create_practice_answer(title='PDF practice action')
        self.client.force_login(self.admin)

        response = self.client.get(reverse('reports:export-pdf'))
        content = response.content

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('clickwise-admin-report.pdf', response['Content-Disposition'])
        self.assertTrue(content.startswith(b'%PDF-1.4'))
        self.assertTrue(content.endswith(b'%%EOF\n'))
        self.assertIn(b'North Lab', content)
        self.assertIn(b'PDF practice action', content)
        self.assertIn(b'Answered practice scenario', content)
        self.assertNotIn(b'south_learner', content)

    def test_reports_show_started_and_completed_participant_activity(self):
        in_progress_lab = self.create_lab('recently-started')
        LabAttempt.objects.create(
            user=self.participant,
            lab=in_progress_lab,
            organization=self.organization,
            status=LabAttempt.Status.IN_PROGRESS,
            started_at=timezone.now(),
        )
        self.client.force_login(self.admin)

        response = self.client.get(reverse('reports:index'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recent activity')
        self.assertContains(response, 'In progress')
        self.assertContains(response, 'Recently Started')
        self.assertContains(response, 'Correct')
        self.assertContains(response, 'North Lab')
        self.assertContains(response, 'time datetime=')
        self.create_practice_answer(title='Practice activity')
        response = self.client.get(reverse('reports:index'))
        self.assertContains(response, 'Correct')
        self.assertContains(response, 'Practice activity')

    def test_reminder_action_explains_delivery_is_not_configured(self):
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse('reports:send-reminder', args=[self.participant.pk]),
        )

        self.assertEqual(response.status_code, 503)
        self.assertContains(
            response,
            'Reminders are not configured, so no message was sent.',
            status_code=503,
        )


class ReportsChartServiceTests(ReportsTestDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.easy_lab = self.create_lab('chart-easy')
        self.hard_lab = self.create_lab(
            'chart-hard-clean',
            difficulty=EmailLab.Difficulty.HARD,
            is_phishing=False,
        )
        self.third_lab = self.create_lab('chart-third')
        self.easy_flag = EmailLabRedFlag.objects.create(
            lab=self.easy_lab,
            code='misspelled-domain',
            label='Misspelled domain',
            element=EmailLabRedFlag.Element.SENDER,
            explanation='The sender domain differs from the expected one.',
        )
        self.hard_flag = EmailLabRedFlag.objects.create(
            lab=self.hard_lab,
            code='generic-greeting',
            label='Generic greeting',
            element=EmailLabRedFlag.Element.BODY,
            explanation='The greeting is not personalized.',
        )
        self.correct_attempt = self.create_attempt(
            self.participant,
            self.organization,
            self.easy_lab,
            'phishing',
        )
        self.incorrect_attempt = self.create_attempt(
            self.participant,
            self.organization,
            self.hard_lab,
            'phishing',
        )
        self.create_attempt(
            self.participant,
            self.organization,
            self.third_lab,
            'legitimate',
        )
        LabFlagOutcome.objects.create(
            attempt=self.correct_attempt,
            red_flag=self.easy_flag,
            found=False,
        )
        LabFlagOutcome.objects.create(
            attempt=self.incorrect_attempt,
            red_flag=self.hard_flag,
            found=True,
        )
        self.skipped_lab = self.create_lab('chart-skipped')
        LabAttempt.objects.create(
            user=self.participant,
            lab=self.skipped_lab,
            status=LabAttempt.Status.IN_PROGRESS,
            started_at=timezone.now(),
        )
        self.date_from = self.today - timedelta(days=6)
        self.date_to = self.today
        self.organization_ids = [self.organization.pk]

    def test_accuracy_trend_groups_by_difficulty_and_interval(self):
        self.create_practice_answer()
        daily = get_accuracy_trend(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )
        weekly = get_accuracy_trend(
            self.organization_ids,
            self.date_from,
            self.date_to,
            granularity='weekly',
        )

        self.assertTrue(daily['has_data'])
        today_index = daily['labels'].index(self.today.isoformat())
        datasets = {dataset['label']: dataset['data'] for dataset in daily['datasets']}
        self.assertEqual(datasets['Easy'][today_index], 50.0)
        self.assertEqual(datasets['Hard'][today_index], 0.0)
        self.assertIn('Practice rounds', datasets)
        self.assertEqual(datasets['Practice rounds'][today_index], 100.0)
        week_start = self.date_from - timedelta(days=self.date_from.weekday())
        expected_week_starts = []
        while week_start <= self.date_to:
            expected_week_starts.append(week_start.isoformat())
            week_start += timedelta(days=7)
        self.assertEqual(weekly['labels'], expected_week_starts)

    def test_attempts_per_lab_include_correct_and_incorrect_counts(self):
        data = get_attempts_by_lab(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )

        values = {
            dataset['label']: dict(zip(data['labels'], dataset['data']))
            for dataset in data['datasets']
        }
        self.assertEqual(values['Correct']['Chart Easy'], 1)
        self.assertEqual(values['Incorrect']['Chart Hard Clean'], 1)

    def test_missed_flags_count_only_flags_not_found(self):
        data = get_missed_flags(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )

        self.assertEqual(data['labels'], ['Misspelled domain'])
        self.assertEqual(data['datasets'][0]['data'], [1])

    def test_outcomes_identify_in_progress_attempts_without_calling_them_skipped(self):
        self.create_practice_answer(answer=ScenarioAttempt.Answer.LEGITIMATE)
        data = get_outcomes(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )

        self.assertEqual(data['labels'], ['Correct', 'Incorrect', 'In progress'])
        self.assertEqual(data['datasets'][0]['data'], [1, 3, 2])

    def test_accuracy_by_difficulty_returns_percentages(self):
        data = get_accuracy_by_difficulty(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )

        self.assertEqual(data['labels'], ['Easy', 'Medium', 'Hard'])
        self.assertEqual(data['datasets'][0]['data'], [50.0, None, 0.0])

    def test_points_and_active_users_are_weekly(self):
        active_learner = get_user_model().objects.create_user(
            username='active_without_completion',
            password='test-only-password',
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=active_learner,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        LabAttempt.objects.create(
            user=active_learner,
            lab=self.easy_lab,
            organization=self.organization,
            status=LabAttempt.Status.IN_PROGRESS,
            started_at=timezone.now(),
        )
        self.create_practice_answer()
        data = get_points_active(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )

        self.assertGreaterEqual(len(data['labels']), 2)
        self.assertEqual(len(data['datasets'][0]['data']), len(data['labels']))
        self.assertEqual(len(data['datasets'][1]['data']), len(data['labels']))
        active_week = data['labels'].index((self.today - timedelta(days=self.today.weekday())).isoformat())
        self.assertEqual(data['datasets'][0]['data'][active_week], 16)
        self.assertEqual(data['datasets'][1]['data'][active_week], 2)

    def test_leaderboard_and_at_risk_use_selected_attempts(self):
        tables = get_report_tables(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )
        entry = tables['leaderboard'][0]

        self.assertEqual(entry['name'], 'learner_one')
        self.assertEqual(entry['points'], 15)
        self.assertEqual(entry['accuracy'], 33.3)
        self.assertEqual(entry['streak'], 1)
        self.assertEqual(tables['at_risk'][0]['risk_reasons'], ['Accuracy below 50%'])

        self.create_attempt(
            self.participant,
            self.organization,
            self.create_lab('chart-fourth'),
            'legitimate',
        )
        updated = get_report_tables(
            self.organization_ids,
            self.date_from,
            self.date_to,
        )
        self.assertEqual(updated['leaderboard'][0]['accuracy'], 25.0)
        self.assertEqual(updated['at_risk'][0]['accuracy'], 25.0)


class ReportsDemoCommandTests(ReportsTestDataMixin, TestCase):
    @override_settings(DEBUG=False)
    def test_demo_seed_is_disabled_outside_debug(self):
        with self.assertRaises(CommandError):
            call_command('seed_reports_demo')

    @override_settings(DEBUG=True)
    def test_demo_seed_creates_repeatable_workspace_data(self):
        call_command('seed_reports_demo', stdout=io.StringIO())

        organization = Organization.objects.get(name='Clickwise Demo Reports')
        self.assertEqual(
            OrganizationMembership.objects.filter(
                organization=organization,
                role=OrganizationMembership.Role.PARTICIPANT,
            ).count(),
            12,
        )
        self.assertEqual(
            EmailLab.objects.filter(organization=organization, is_active=True).count(),
            12,
        )
        self.assertTrue(
            LabAttempt.objects.filter(
                organization=organization,
                status=LabAttempt.Status.IN_PROGRESS,
            ).exists(),
        )
