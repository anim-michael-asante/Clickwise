from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from game.models import (
    Organization,
    OrganizationMembership,
    Plan,
    Scenario,
    ScenarioAttempt,
    ScenarioCategory,
    TrainingRound,
)
from .models import EmailLab, EmailLabLink, EmailLabPathStep, EmailLabRedFlag, LabAttempt, LearningModule, LearningPath
from .scoring import score_lab_attempt

class LearningPathPageTests(TestCase):
    def test_anonymous_visitors_are_sent_to_login(self):
        response = self.client.get(reverse('learn:paths'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('learn:paths')}")

    def test_participant_sees_an_empty_library_without_sample_content(self):
        user = get_user_model().objects.create_user(
            username='learner', password='test-only-password', first_name='Ama', last_name='K.',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('learn:paths'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['paths']), 0)
        self.assertContains(response, 'Learn to Spot Phishing')
        self.assertContains(response, 'No learning paths yet')
        self.assertNotContains(response, 'Sample data')
        self.assertNotContains(response, 'Mobile Money Scams')
        self.assertNotContains(response, 'style=')
        self.assertNotContains(response, 'onclick=')
        self.assertNotContains(response, 'onerror=')
        self.assertContains(response, 'aria-current="page"')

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
        lab = EmailLab.objects.create(
            slug='header-score-lab', title='Header score lab', difficulty='easy',
            is_phishing=True, category='Email safety', sender_name='Training Desk',
            sender_email='desk@training.test', recipient='learner@participants.clickwise.test',
            subject='Review this', body_html='<p>Fictional notice.</p>',
            correct_verdict='phishing', explanation='Check the sender.',
            safe_action='Verify independently.', is_active=True,
        )
        LabAttempt.objects.create(
            user=user, lab=lab, organization=organization, status=LabAttempt.Status.COMPLETED,
            verdict='phishing', score=4, is_scored=True, completed_at=timezone.now(),
        )
        self.client.force_login(user)

        response = self.client.get(reverse('learn:paths'))

        self.assertContains(response, 'aria-label="5 points"')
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
        modules = self.client.get(reverse('learn:coming-soon', args=['modules']))
        missing = self.client.get(reverse('learn:path-detail', args=['unknown-path']))
        self.assertEqual(detail.status_code, 404)
        self.assertRedirects(modules, reverse('learn:modules'))
        self.assertEqual(missing.status_code, 404)


class EmailLabTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='lab_learner', password='test-only-password',
        )
        self.client.force_login(self.user)

    def make_lab(self, slug='safe-inbox', **overrides):
        values = {
            'slug': slug, 'title': 'A fictional inbox message', 'difficulty': 'easy',
            'is_phishing': True, 'category': 'Email safety',
            'sender_name': 'Training Desk', 'sender_email': 'desk@training.test',
            'recipient': 'learner@participants.clickwise.test', 'subject': 'Please review',
            'body_html': '<p>Review this <a href="https://portal.test/login">message</a></p>',
            'header_summary': {'spf': 'pass', 'dkim': 'pass', 'dmarc': 'fail'},
            'hints': ['Check the sender domain.'], 'correct_verdict': 'phishing',
            'explanation': 'The sender uses an unexpected domain.',
            'safe_action': 'Contact the sender using a known channel.', 'is_active': True,
            'points_value': 10,
        }
        values.update(overrides)
        return EmailLab.objects.create(**values)

    def test_completed_attempt_result_page_renders_feedback(self):
        lab = self.make_lab('completed-result')
        attempt = LabAttempt.objects.create(
            user=self.user,
            lab=lab,
            verdict='phishing',
            score=8,
            status=LabAttempt.Status.COMPLETED,
            is_scored=True,
            completed_at=timezone.now(),
        )

        response = self.client.get(reverse('learn:lab-result', args=[attempt.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, lab.title)
        self.assertContains(response, '<h1>Correct</h1>', html=True)
        self.assertContains(response, 'The sender uses an unexpected domain.')
        self.assertContains(response, '>8</span>', html=False)

    def test_result_shows_supportive_flag_statuses_and_annotated_message(self):
        lab = self.make_lab('annotated-result', body_html='<p>Confirm your password now.</p>')
        sender_flag = EmailLabRedFlag.objects.create(
            lab=lab, code='sender-domain', label='Unexpected sender domain', element='sender',
            explanation='The sender domain does not match the known service.',
        )
        EmailLabRedFlag.objects.create(
            lab=lab, code='body-threat', label='Urgent password request', element='body',
            explanation='Unexpected password requests are unsafe.',
            highlight_texts=['Confirm your password now.'],
        )
        attempt = LabAttempt.objects.create(
            user=self.user, lab=lab, verdict='phishing', flags_found=[sender_flag.code],
            score=10, status=LabAttempt.Status.COMPLETED, is_scored=True, completed_at=timezone.now(),
        )
        response = self.client.get(reverse('learn:lab-result', args=[attempt.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Spotted')
        self.assertContains(response, 'Review this cue')
        self.assertContains(response, 'href="#flag-sender-domain"')
        self.assertContains(response, 'href="#flag-body-threat"')
        self.assertContains(response, 'You spotted 1 of 2 cues.')
        self.assertContains(response, '>Confirm your password now.</a>', html=False)
        self.assertNotContains(response, 'Missed')

    def test_htmx_feedback_updates_nav_counters_and_supports_incorrect_answer(self):
        lab = self.make_lab('htmx-feedback')
        EmailLabRedFlag.objects.create(
            lab=lab, code='sender-domain-1', label='Unexpected sender', element='sender',
            explanation='The sender is unfamiliar.',
        )
        attempt = LabAttempt.objects.create(user=self.user, lab=lab)
        response = self.client.post(
            reverse('learn:lab-submit', args=[lab.slug]),
            {'verdict': 'legitimate'}, HTTP_HX_REQUEST='true',
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Not quite')
        self.assertContains(response, 'You chose Clean. The message is Phishing.')
        self.assertContains(response, 'id="participant-points" hx-swap-oob="outerHTML"')
        self.assertContains(response, 'id="participant-streak" hx-swap-oob="outerHTML"')
        self.assertContains(response, 'aria-live="polite"')

    def test_lab_player_does_not_receive_answer_key_and_email_html_is_sanitized(self):
        lab = self.make_lab(body_html='<p onclick="run()">Hello <script>run()</script><a href="https://portal.test">Review</a></p>')
        EmailLabLink.objects.create(lab=lab, display_text='Review', real_url='https://portal.test/login')
        response = self.client.get(reverse('learn:lab-detail', args=[lab.slug]))
        body = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'is_phishing')
        self.assertNotContains(response, 'correct_verdict')
        self.assertNotContains(response, 'unexpected domain')
        self.assertNotContains(response, 'onclick')
        self.assertNotContains(response, '<script>run()</script>')
        self.assertIn('sandbox="allow-same-origin"', body)
        self.assertNotIn('<a href=', lab.body_html)
        self.assertNotIn('<script', lab.body_html)
        self.assertCountEqual(
            [value for value, _label in response.context['verdict_choices']],
            ['phishing', 'legitimate'],
        )
        self.assertContains(response, 'name="verdict" value="phishing"')
        self.assertContains(response, 'name="verdict" value="legitimate"')

    def test_lab_list_and_path_module_show_published_admin_content(self):
        path = LearningPath.objects.create(
            title='Email awareness', slug='email-awareness', description='Learn to inspect email safely.',
            is_published=True,
        )
        module = LearningModule.objects.create(
            path=path, title='Spot sender mismatches', slug='spot-sender-mismatches',
            content='Review the sender details.', is_published=True,
        )
        lab = self.make_lab('path-lab', learning_module=module)
        EmailLabPathStep.objects.create(path=path, lab=lab, order=1)
        self.assertContains(self.client.get(reverse('learn:labs')), lab.title)
        self.assertContains(self.client.get(reverse('learn:path-detail', args=[path.slug])), lab.title)
        response = self.client.get(reverse('learn:module-detail', args=[path.slug, module.slug]))
        self.assertContains(response, 'Review the sender details.')
        self.assertContains(response, lab.title)

    @override_settings(PHISHING_LAB_UNLOCK_THRESHOLD=1)
    def test_path_detail_hides_locked_labs_and_incomplete_lab_categories(self):
        path = LearningPath.objects.create(
            title='Email safety test path', slug='email-safety-test-path',
            description='A test path.', is_published=True,
        )
        easy = self.make_lab('path-easy', title='Easy practice title', category='Private easy category')
        medium = self.make_lab('path-medium', title='Locked medium title', difficulty='medium', category='Private medium category')
        hard = self.make_lab('path-hard', title='Locked hard title', difficulty='hard', category='Private hard category')
        for order, lab in enumerate((easy, medium, hard), start=1):
            EmailLabPathStep.objects.create(path=path, lab=lab, order=order)

        response = self.client.get(reverse('learn:path-detail', args=[path.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['lab_count'], 3)
        self.assertContains(response, easy.title)
        self.assertNotContains(response, medium.title)
        self.assertNotContains(response, hard.title)
        self.assertNotContains(response, 'Private easy category')
        self.assertNotContains(response, 'Private medium category')
        self.assertContains(response, 'Complete 1 Easy labs to unlock Medium labs.')
        self.assertContains(response, 'Complete 1 Medium labs to unlock Hard labs.')

    @override_settings(PHISHING_LAB_UNLOCK_THRESHOLD=1)
    def test_path_detail_derives_progress_and_resumes_the_next_lab(self):
        path = LearningPath.objects.create(
            title='Progress test path', slug='progress-test-path',
            description='A test path.', is_published=True,
        )
        completed = self.make_lab('progress-completed', category='Completed category')
        underway = self.make_lab('progress-underway', title='Current practice item')
        medium = self.make_lab('progress-medium', title='Medium practice item', difficulty='medium')
        hard = self.make_lab('progress-hard', title='Locked hard practice item', difficulty='hard')
        labs = (completed, underway, medium, hard)
        for order, lab in enumerate(labs, start=1):
            EmailLabPathStep.objects.create(path=path, lab=lab, order=order)
        LabAttempt.objects.create(
            user=self.user, lab=completed, verdict='phishing', score=7,
            status=LabAttempt.Status.COMPLETED, is_scored=True,
            completed_at=timezone.now(),
        )
        LabAttempt.objects.create(user=self.user, lab=underway)

        response = self.client.get(reverse('learn:path-detail', args=[path.slug]))

        self.assertEqual(response.context['completed_lab_count'], 1)
        self.assertEqual(response.context['earned_lab_points'], 7)
        self.assertEqual(response.context['progress_percent'], 25)
        self.assertEqual(response.context['next_lab'].pk, underway.pk)
        self.assertContains(response, 'Completed · 7 points · Completed category')
        self.assertContains(response, 'In progress')
        self.assertContains(response, 'Resume')
        self.assertContains(response, 'Continue learning')
        self.assertNotContains(response, hard.title)

    def test_builtin_lab_fixture_titles_use_valid_utf8_and_neutralized_copy(self):
        import json
        from pathlib import Path

        fixture = Path(__file__).parent / 'fixtures' / 'phishing_labs.json'
        labs = json.loads(fixture.read_text(encoding='utf-8'))
        self.assertEqual(len(labs), 30)
        for difficulty in EmailLab.Difficulty.values:
            self.assertEqual(
                sum(lab['difficulty'] == difficulty for lab in labs),
                10,
            )
        titles = {lab['slug']: lab['title'] for lab in labs}
        self.assertEqual(titles['hard-invoice-thread-hijack'], 'Re: invoice 318 — revised settlement account')
        self.assertEqual(titles['hard-genuine-vendor-invoice'], 'Invoice with an attachment')
        self.assertNotIn('Ã', ''.join(titles.values()))
        self.assertNotIn('â', ''.join(titles.values()))
        bank = next(lab for lab in labs if lab['slug'] == 'easy-bank-suspension')
        self.assertEqual(bank['red_flags'][1][3], ['Dear Customer,', 'Confirm your password immediately to prevent suspension.'])
        self.assertNotIn('â', json.dumps(labs, ensure_ascii=False))

    def test_lab_catalog_is_paginated_and_keeps_difficulty_filter(self):
        for index in range(13):
            self.make_lab(slug=f'catalog-lab-{index:02d}')

        response = self.client.get(reverse('learn:labs'), {'difficulty': 'easy', 'page': 2})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['labs_page'].number, 2)
        self.assertEqual(len(response.context['labs_page']), 1)
        self.assertEqual(response.context['lab_count'], 13)
        self.assertContains(response, 'Page 2 of 2')
        self.assertContains(response, 'difficulty=easy&amp;page=1')

    def test_link_persistence_rejects_non_reserved_domains(self):
        lab = self.make_lab()
        link = EmailLabLink(lab=lab, display_text='unsafe', real_url='https://example.com/path')
        with self.assertRaises(ValidationError):
            link.save()

    def test_scoring_uses_server_answer_key_and_hints_reduce_points(self):
        lab = self.make_lab()
        EmailLabRedFlag.objects.create(lab=lab, code='sender-domain', label='Sender domain', element='sender', explanation='Domain mismatch.')
        result = score_lab_attempt(lab, 'phishing', ['sender'], 1)
        self.assertTrue(result.verdict_correct)
        self.assertEqual(result.total, 10)
        self.assertEqual(result.found_codes, frozenset({'sender-domain'}))
        wrong = score_lab_attempt(lab, 'legitimate', ['sender'], 0)
        self.assertFalse(wrong.verdict_correct)
        self.assertEqual(wrong.total, 2)

    def test_lab_form_selects_specific_phishing_clues_before_verdict(self):
        lab = self.make_lab('specific-clue-selection')
        sender_flag = EmailLabRedFlag.objects.create(
            lab=lab, code='sender-domain', label='Sender domain does not match',
            element='sender', explanation='The sending domain is unexpected.',
        )
        subject_flag = EmailLabRedFlag.objects.create(
            lab=lab, code='urgent-subject', label='Urgent subject line',
            element='subject', explanation='The subject uses pressure.',
        )

        page = self.client.get(reverse('learn:lab-detail', args=[lab.slug]))
        self.assertContains(page, 'value="cue:sender-domain"')
        self.assertContains(page, 'name="verdict" value="phishing"')
        self.assertContains(page, 'data-sign-filter="sender" aria-pressed="false"')
        self.assertNotContains(page, 'IMPERSONATION')
        self.assertLess(
            page.content.index(b'Where did you notice something?'),
            page.content.index(b'What do you think?'),
        )

        attempt = page.context['attempt']
        response = self.client.post(reverse('learn:lab-submit', args=[lab.slug]), {
            'verdict': 'phishing',
            'flag': ['area:sender', 'cue:sender-domain'],
        }, HTTP_HX_REQUEST='true')

        self.assertEqual(response.status_code, 200)
        attempt.refresh_from_db()
        self.assertEqual(attempt.flags_found, [sender_flag.code])
        self.assertEqual(attempt.score, 12)
        self.assertTrue(attempt.flag_outcomes.get(red_flag=sender_flag).found)
        self.assertFalse(attempt.flag_outcomes.get(red_flag=subject_flag).found)

    def test_clean_lab_offers_decoys_and_scores_selected_decoys_as_false_signs(self):
        lab = self.make_lab('clean-message', is_phishing=False, correct_verdict='legitimate')
        other_lab = self.make_lab('other-message')
        decoy = EmailLabRedFlag.objects.create(
            lab=other_lab, code='unusual-sender-domain', label='Sender domain looks unfamiliar',
            element='sender', explanation='This sender domain is not expected.',
        )

        page = self.client.get(reverse('learn:lab-detail', args=[lab.slug]))
        decoy_value = f'decoy:{other_lab.pk}:{decoy.code}'
        self.assertContains(page, f'value="{decoy_value}"')
        attempt = page.context['attempt']
        response = self.client.post(reverse('learn:lab-submit', args=[lab.slug]), {
            'verdict': 'legitimate', 'flag': [decoy_value],
        }, HTTP_HX_REQUEST='true')

        self.assertEqual(response.status_code, 200)
        attempt.refresh_from_db()
        self.assertEqual(attempt.score, 9)
        self.assertEqual(attempt.flags_found, [])
        self.assertEqual(attempt.false_flags, [decoy_value])

    def test_answer_is_scored_once_and_feedback_shows_missed_flags(self):
        lab = self.make_lab()
        EmailLabRedFlag.objects.create(lab=lab, code='sender-domain', label='Sender domain', element='sender', explanation='Domain mismatch.')
        response = self.client.get(reverse('learn:lab-detail', args=[lab.slug]))
        attempt = response.context['attempt']
        response = self.client.post(reverse('learn:lab-submit', args=[lab.slug]), {
            'verdict': 'phishing', 'flag': [],
        }, HTTP_HX_REQUEST='true')
        self.assertContains(response, 'Domain mismatch.')
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_scored)
        earned = attempt.score
        response = self.client.get(reverse('learn:lab-detail', args=[lab.slug]))
        retry = response.context['attempt']
        self.client.post(reverse('learn:lab-submit', args=[lab.slug]), {'verdict': 'phishing'})
        retry.refresh_from_db()
        self.assertFalse(retry.is_scored)
        self.assertEqual(LabAttempt.objects.filter(user=self.user, lab=lab, is_scored=True).count(), 1)
        self.assertEqual(earned, 10)

    def test_random_lab_chooses_an_unseen_lab_first(self):
        done = self.make_lab('seen-lab')
        next_lab = self.make_lab('unseen-lab')
        LabAttempt.objects.create(
            user=self.user, lab=done, status=LabAttempt.Status.COMPLETED,
            verdict='phishing', is_scored=True, completed_at=timezone.now(), score=10,
        )
        response = self.client.get(reverse('learn:random-lab'))
        self.assertRedirects(response, reverse('learn:lab-detail', args=[next_lab.slug]))

    @override_settings(PHISHING_LAB_UNLOCK_THRESHOLD=1)
    def test_difficulty_gate_is_enforced_by_the_view(self):
        medium = self.make_lab('medium-lab', difficulty='medium', is_phishing=False, correct_verdict='legitimate')
        self.assertEqual(self.client.get(reverse('learn:lab-detail', args=[medium.slug])).status_code, 302)
        easy = self.make_lab('easy-lab')
        LabAttempt.objects.create(
            user=self.user, lab=easy, status=LabAttempt.Status.COMPLETED,
            verdict='phishing', is_scored=True, completed_at=timezone.now(), score=10,
        )
        self.assertEqual(self.client.get(reverse('learn:lab-detail', args=[medium.slug])).status_code, 200)

    def test_organization_visibility_hides_labs_from_other_workspaces(self):
        first = Organization.objects.create(name='First lab workspace', plan=Plan.objects.get(code='free'))
        second = Organization.objects.create(name='Second lab workspace', plan=Plan.objects.get(code='free'))
        OrganizationMembership.objects.create(organization=first, user=self.user, role=OrganizationMembership.Role.PARTICIPANT)
        tenant_lab = self.make_lab('tenant-only-lab', organization=second, is_builtin=False)
        self.assertEqual(self.client.get(reverse('learn:lab-detail', args=[tenant_lab.slug])).status_code, 404)

    def test_admin_can_import_fictional_labs_and_preview_the_answer_key(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        import json
        staff = get_user_model().objects.create_superuser('lab_admin', 'admin@clickwise.test', 'test-only-password')
        self.client.force_login(staff)
        row = {
            'slug': 'admin-imported-lab', 'title': 'Imported safe lab', 'difficulty': 'easy',
            'is_phishing': False, 'category': 'Email safety', 'technique_tags': [],
            'sender_name': 'Library', 'sender_email': 'library@community.test',
            'reply_to': '', 'recipient': 'learner@participants.clickwise.test',
            'subject': 'Opening hours', 'body_html': '<p>Library update.</p>',
            'header_summary': {}, 'hints': [], 'correct_verdict': 'legitimate',
            'explanation': 'This is a routine notice.', 'safe_action': 'Check the notice details.',
            'mitre_attack': '', 'points_value': 10, 'estimated_time': 2,
            'is_active': True, 'is_builtin': True, 'organization': None,
            'learning_module': None, 'order': 1, 'links': [], 'attachments': [], 'red_flags': [],
        }
        upload = SimpleUploadedFile('labs.json', json.dumps([row]).encode(), content_type='application/json')
        response = self.client.post(reverse('admin:learn_emaillab_import'), {'file': upload})
        self.assertEqual(response.status_code, 302)
        lab = EmailLab.objects.get(slug=row['slug'])
        self.assertFalse(lab.is_builtin)
        preview = self.client.get(reverse('admin:learn_emaillab_preview', args=[lab.pk]))
        self.assertContains(preview, 'This is a routine notice.')

        from django.contrib import admin
        from learn.admin import EmailLabAdmin
        request = RequestFactory().post('/admin/learn/emaillab/')
        request.user = staff
        exported = EmailLabAdmin(EmailLab, admin.site).export_selected_json(
            request, EmailLab.objects.filter(pk=lab.pk),
        )
        exported_rows = json.loads(exported.content)
        self.assertEqual(exported_rows[0]['slug'], lab.slug)
        self.assertIsNone(exported_rows[0]['organization'])

    def test_learning_path_admin_ui_exposes_lab_management(self):
        staff = get_user_model().objects.create_superuser('library_admin', 'library@clickwise.test', 'test-only-password')
        self.client.force_login(staff)
        response = self.client.get(reverse('admin:learn_learningpath_changelist'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Create email lab')
        self.assertContains(response, 'Import labs')

    def test_workspace_staff_cannot_access_global_learning_admin(self):
        staff = get_user_model().objects.create_user(
            username='workspace_library_admin', password='test-only-password', is_staff=True,
        )
        organization = Organization.objects.create(
            name='Workspace library test', plan=Plan.objects.get(code='free'),
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=staff,
            role=OrganizationMembership.Role.ADMIN,
        )
        lab = self.make_lab()
        LabAttempt.objects.create(user=self.user, lab=lab)
        self.client.force_login(staff)

        urls = (
            reverse('admin:learn_emaillab_changelist'),
            reverse('admin:learn_emaillab_change', args=[lab.pk]),
            reverse('admin:learn_emaillab_preview', args=[lab.pk]),
            reverse('admin:learn_emaillab_import'),
            reverse('admin:learn_labattempt_changelist'),
            reverse('admin:learn_organizationemaillabvisibility_changelist'),
        )
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_seed_command_is_idempotent_and_loads_ten_labs_per_difficulty(self):
        call_command('load_phishing_labs', verbosity=0)
        call_command('load_phishing_labs', verbosity=0)
        self.assertEqual(EmailLab.objects.filter(is_builtin=True, is_active=True).count(), 30)
        for difficulty in EmailLab.Difficulty.values:
            group = EmailLab.objects.filter(
                is_builtin=True,
                is_active=True,
                difficulty=difficulty,
            )
            self.assertEqual(group.count(), 10)
            self.assertEqual(group.filter(is_phishing=True).count(), 7)
            self.assertEqual(group.filter(is_phishing=False).count(), 3)

    def test_seed_deactivates_legacy_excess_labs_without_deleting_attempts(self):
        call_command('load_phishing_labs', verbosity=0)
        module = LearningModule.objects.get(slug='email-safety-practice')
        legacy = self.make_lab(
            'legacy-excess-lab',
            is_builtin=True,
            learning_module=module,
        )
        EmailLabPathStep.objects.create(
            path=module.path,
            lab=legacy,
            order=31,
        )
        legacy_attempt = LabAttempt.objects.create(user=self.user, lab=legacy)

        call_command('load_phishing_labs', verbosity=0)

        legacy.refresh_from_db()
        self.assertFalse(legacy.is_active)
        self.assertTrue(LabAttempt.objects.filter(pk=legacy_attempt.pk).exists())
        self.assertEqual(EmailLab.objects.filter(is_builtin=True, is_active=True).count(), 30)
