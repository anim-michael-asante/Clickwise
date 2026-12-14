import json
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils.dateparse import parse_datetime

from learn.models import (
    EmailLab, EmailLabAttachment, EmailLabLink, EmailLabPathStep,
    EmailLabRedFlag, LearningModule, LearningPath,
)


class Command(BaseCommand):
    help = 'Load or refresh 30 built-in phishing awareness email labs.'

    def handle(self, *args, **options):
        fixture = Path(__file__).resolve().parents[2] / 'fixtures' / 'phishing_labs.json'
        try:
            records = json.loads(fixture.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f'Could not read lab fixture: {exc}') from exc
        counts = Counter(row.get('difficulty') for row in records)
        expected = {difficulty: 10 for difficulty in EmailLab.Difficulty.values}
        if len(records) != 30 or counts != expected:
            raise CommandError(
                'The lab fixture must contain exactly 10 easy, 10 medium, '
                f'and 10 hard labs; found {dict(counts)}.',
            )

        path, _ = LearningPath.objects.update_or_create(
            slug='email-safety-labs', defaults={
                'title': 'Email Safety Labs', 'category': 'Email Safety',
                'description': 'Practise spotting suspicious messages in realistic, fictional inbox scenarios.',
                'difficulty': LearningPath.Difficulty.EASY,
                'estimated_minutes': 60, 'display_order': 1, 'is_published': True,
            },
        )
        module, _ = LearningModule.objects.update_or_create(
            path=path, slug='email-safety-practice', defaults={
                'title': 'Email Safety Practice',
                'summary': 'A guided collection of safe, fictional email scenarios.',
                'content': 'Review each message carefully. Look at the sender, wording, links, attachments, and headers before deciding.',
                'estimated_minutes': 60, 'display_order': 1, 'is_published': True,
            },
        )
        fixture_slugs = [row['slug'] for row in records]
        legacy_lab_ids = list(
            EmailLab.objects.filter(is_builtin=True)
            .filter(Q(learning_module=module) | Q(path_steps__path=path))
            .exclude(slug__in=fixture_slugs)
            .values_list('pk', flat=True)
            .distinct()
        )
        if legacy_lab_ids:
            EmailLab.objects.filter(pk__in=legacy_lab_ids).update(is_active=False)
        EmailLabPathStep.objects.filter(path=path).exclude(
            lab__slug__in=fixture_slugs,
        ).delete()
        loaded = 0
        for order, row in enumerate(records, start=1):
            auth = row.get('auth', ['unknown', 'unknown', 'unknown'])
            auth = (auth + ['unknown'] * 3)[:3]
            sent_at = parse_datetime(row.get('sent_at', ''))
            if sent_at is None:
                sent_at = parse_datetime('2026-01-15T09:00:00+00:00')
            data = {
                'title': row['title'], 'difficulty': row['difficulty'],
                'is_phishing': row['is_phishing'], 'category': row['category'],
                'technique_tags': row.get('technique_tags', []),
                'sender_name': row['sender_name'], 'sender_email': row['sender_email'],
                'reply_to': row.get('reply_to', ''), 'recipient': 'learner@participants.clickwise.test',
                'subject': row['subject'], 'sent_at': sent_at, 'body_html': row['body_html'],
                'header_summary': {
                    'spf': auth[0], 'dkim': auth[1], 'dmarc': auth[2],
                    'return_path': row.get('return_path', row.get('reply_to') or row['sender_email']),
                    'received_chain': ['mx1.clickwise.test', 'mail-gateway.training.example'],
                },
                'hints': row.get('hints', []),
                'correct_verdict': 'phishing' if row['is_phishing'] else 'legitimate',
                'explanation': row['explanation'], 'safe_action': row['safe_action'],
                'mitre_attack': row.get('mitre_attack', ''),
                'points_value': {'easy': 10, 'medium': 20, 'hard': 30}[row['difficulty']],
                'estimated_time': 2, 'is_active': True, 'is_builtin': True,
                'organization': None, 'learning_module': module, 'order': order,
            }
            lab, created = EmailLab.objects.update_or_create(slug=row['slug'], defaults=data)
            EmailLabPathStep.objects.update_or_create(path=path, lab=lab, defaults={'order': order})
            for idx, flag in enumerate(row.get('red_flags', []), start=1):
                element, label, explanation = flag[:3]
                highlight_texts = flag[3] if len(flag) > 3 else []
                EmailLabRedFlag.objects.update_or_create(
                    lab=lab, code=f'{element}-{idx}',
                    defaults={'element': element, 'label': label, 'explanation': explanation, 'highlight_texts': highlight_texts},
                )
            for idx, link in enumerate(row.get('links', []), start=1):
                display_text, real_url, malicious = link
                EmailLabLink.objects.update_or_create(
                    lab=lab, order=idx,
                    defaults={'display_text': display_text, 'real_url': real_url, 'is_malicious': malicious},
                )
            for attachment in row.get('attachments', []):
                name, file_type, size, flagged = attachment
                EmailLabAttachment.objects.update_or_create(
                    lab=lab, name=name,
                    defaults={'file_type': file_type, 'size_label': size, 'flagged': flagged},
                )
            loaded += 1
        self.stdout.write(self.style.SUCCESS(f'Loaded {loaded} built-in labs into {path.title}.'))
