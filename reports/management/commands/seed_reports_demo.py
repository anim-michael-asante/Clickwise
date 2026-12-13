import random
from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from game.models import (
    Organization,
    OrganizationMembership,
    Plan,
    Team,
    TeamMembership,
)
from learn.models import EmailLab, EmailLabRedFlag, LabAttempt, LabFlagOutcome
from reports.services import invalidate_reports_cache


ORGANIZATION_NAME = 'Clickwise Demo Reports'
LEARNER_COUNT = 12


class Command(BaseCommand):
    help = 'Create synthetic organization, learner and lab data for Reports development.'

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Demo report data can only be created when DEBUG is enabled.')
        plan = Plan.objects.filter(code='free', is_active=True).first()
        if plan is None:
            raise CommandError('Create an active Free plan before seeding report data.')
        users = get_user_model()
        generator = random.Random(2026)
        with transaction.atomic():
            organization, _ = Organization.objects.get_or_create(
                name=ORGANIZATION_NAME,
                defaults={'plan': plan},
            )
            labs = list(self._labs(organization))
            teams = [
                Team.objects.get_or_create(
                    organization=organization,
                    name=f'Demo Team {number}',
                )[0]
                for number in (1, 2)
            ]
            participants = []
            for number in range(1, LEARNER_COUNT + 1):
                username = f'demo_reports_learner_{number:02d}'
                participant = users.objects.filter(username=username).first()
                if participant is None:
                    participant = users.objects.create_user(
                        username=username,
                        first_name='Demo',
                        last_name=f'Learner {number:02d}',
                    )
                    participant.set_unusable_password()
                    participant.save(update_fields=('password',))
                membership, _ = OrganizationMembership.objects.get_or_create(
                    organization=organization,
                    user=participant,
                    defaults={'role': OrganizationMembership.Role.PARTICIPANT},
                )
                TeamMembership.objects.get_or_create(
                    team=teams[(number - 1) % len(teams)],
                    membership=membership,
                )
                participants.append(participant)

            attempts_created = 0
            outcomes = []
            today = timezone.localdate()
            accuracy_by_difficulty = {
                EmailLab.Difficulty.EASY: 0.84,
                EmailLab.Difficulty.MEDIUM: 0.68,
                EmailLab.Difficulty.HARD: 0.52,
            }
            for user_index, participant in enumerate(participants):
                for lab_index, lab in enumerate(labs):
                    if generator.random() > 0.72:
                        continue
                    is_correct = generator.random() < accuracy_by_difficulty[lab.difficulty]
                    verdict = (
                        lab.correct_verdict
                        if is_correct
                        else 'legitimate' if lab.correct_verdict == 'phishing' else 'phishing'
                    )
                    completed_at = timezone.make_aware(
                        datetime.combine(
                            today - timedelta(days=(user_index * 7 + lab_index * 3) % 90),
                            time.min,
                        ),
                        timezone.get_current_timezone(),
                    ) + timedelta(minutes=generator.randint(30, 1380))
                    attempt, created = LabAttempt.objects.get_or_create(
                        user=participant,
                        lab=lab,
                        is_scored=True,
                        defaults={
                            'organization': organization,
                            'status': LabAttempt.Status.COMPLETED,
                            'verdict': verdict,
                            'score': lab.points_value if is_correct else lab.points_value // 3,
                            'completed_at': completed_at,
                        },
                    )
                    if not created:
                        continue
                    attempt.started_at = completed_at - timedelta(minutes=generator.randint(3, 18))
                    attempt.save(update_fields=('started_at', 'completed_at'))
                    attempts_created += 1
                    for flag in lab.red_flags.all():
                        outcomes.append(LabFlagOutcome(
                            attempt=attempt,
                            red_flag=flag,
                            found=generator.random() < (
                                accuracy_by_difficulty[lab.difficulty] + 0.08
                            ),
                        ))
            LabFlagOutcome.objects.bulk_create(outcomes, ignore_conflicts=True)

            in_progress_created = 0
            for participant, lab in zip(participants[:4], labs[-4:]):
                attempt, created = LabAttempt.objects.get_or_create(
                    user=participant,
                    lab=lab,
                    status=LabAttempt.Status.IN_PROGRESS,
                    defaults={'organization': organization},
                )
                if created:
                    attempt.started_at = timezone.now() - timedelta(days=2)
                    attempt.save(update_fields=('started_at',))
                    in_progress_created += 1

        invalidate_reports_cache(organization.pk)
        self.stdout.write(self.style.SUCCESS(
            f'Seeded {ORGANIZATION_NAME}: {len(participants)} learners, '
            f'{attempts_created} completed labs, {in_progress_created} in progress. '
            'Select this organization in Reports as a superuser.',
        ))

    def _labs(self, organization):
        levels = (
            (EmailLab.Difficulty.EASY, 'Easy'),
            (EmailLab.Difficulty.MEDIUM, 'Medium'),
            (EmailLab.Difficulty.HARD, 'Hard'),
        )
        for index in range(1, 13):
            difficulty, difficulty_label = levels[(index - 1) // 4]
            is_phishing = index % 3 != 0
            lab, _ = EmailLab.objects.get_or_create(
                slug=f'clickwise-demo-reports-{index:02d}',
                defaults={
                    'title': f'Demo {difficulty_label} Lab {index:02d}',
                    'difficulty': difficulty,
                    'is_phishing': is_phishing,
                    'category': 'Demo training',
                    'sender_name': 'Training Desk',
                    'sender_email': 'training@demo.test',
                    'subject': 'Practice identifying email warning signs',
                    'body_html': '<p>Fictional training email for report demonstrations.</p>',
                    'correct_verdict': 'phishing' if is_phishing else 'legitimate',
                    'explanation': 'Review the sender, greeting and request for context.',
                    'safe_action': 'Verify unexpected requests through a trusted channel.',
                    'points_value': 10 + (index % 3) * 5,
                    'is_active': True,
                    'organization': organization,
                },
            )
            for code, label, element in (
                ('misspelled-domain', 'Misspelled domain', EmailLabRedFlag.Element.SENDER),
                ('generic-greeting', 'Generic greeting', EmailLabRedFlag.Element.BODY),
                ('urgent-threat', 'Urgent threat', EmailLabRedFlag.Element.SUBJECT),
            ):
                EmailLabRedFlag.objects.get_or_create(
                    lab=lab,
                    code=code,
                    defaults={
                        'label': label,
                        'element': element,
                        'explanation': f'Demo signal: {label.lower()}.',
                    },
                )
            yield lab
