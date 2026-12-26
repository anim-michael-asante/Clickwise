from functools import wraps
import re
import secrets
import time

from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from game.views import _participant_membership, player_context

from .models import (
    EmailLab, EmailLabPathStep, EmailLabRedFlag, LabAttempt, LabFlagOutcome,
    LearningModule, LearningPath, OrganizationEmailLabVisibility,
)
from .scoring import HINT_COST, score_lab_attempt


FALLBACK_DECOY_SIGNS = {
    'sender': ('sender-domain-mismatch', 'Display name and sender address do not match'),
    'subject': ('unexpected-subject-deadline', 'Subject adds an unexpected deadline'),
    'body': ('password-or-payment-request', 'Message asks for a password or payment'),
    'link': ('link-label-mismatch', 'Link destination differs from its visible text'),
    'attachment': ('active-content-attachment', 'Unexpected attachment asks you to enable active content'),
    'header': ('authentication-mismatch', 'Email authentication results disagree'),
}
LAB_ATTEMPT_START_LIMIT = 12
LAB_ATTEMPT_START_WINDOW_SECONDS = 24 * 60 * 60


def _verdict_label(verdict):
    return 'Phishing' if verdict == 'phishing' else 'Clean'


def _participant_page(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect('game:dashboard')
        return view(request, *args, **kwargs)
    return wrapped


def _learning_context(request, active_tab):
    participant = player_context(request)
    return {
        'participant_points': participant['points'],
        'participant_streak': participant['streak'],
        'active_nav': 'learn',
        'active_learn_tab': active_tab,
    }


def _lab_sign_choices(user, lab):
    """Return keyed true cues plus a small, plausible set of decoys per email area."""
    signs = [
        {'value': f'cue:{flag.code}', 'code': flag.code, 'label': flag.label,
         'element': flag.element, 'is_decoy': False}
        for flag in lab.red_flags.all()
    ]
    other_visible_labs = _visible_labs(user).exclude(pk=lab.pk)
    for element, _label in EmailLabRedFlag.Element.choices:
        current_labels = {sign['label'] for sign in signs if sign['element'] == element}
        decoys = (
            EmailLabRedFlag.objects.filter(lab__in=other_visible_labs, element=element)
            .exclude(label__in=current_labels).order_by('lab__slug', 'pk')[:2]
        )
        decoy_count = 0
        for flag in decoys:
            signs.append({
                'value': f'decoy:{flag.lab_id}:{flag.code}', 'code': flag.code,
                'label': flag.label, 'element': flag.element, 'is_decoy': True,
            })
            decoy_count += 1
        fallback_code, fallback_label = FALLBACK_DECOY_SIGNS[element]
        if decoy_count < 2 and fallback_label not in current_labels:
            signs.append({
                'value': f'decoy:0:{fallback_code}', 'code': fallback_code,
                'label': fallback_label, 'element': element, 'is_decoy': True,
            })
    return signs


@_participant_page
def paths(request):
    published_paths = list(
        LearningPath.objects.filter(is_published=True)
        .annotate(lessons=Count('modules', filter=Q(modules__is_published=True), distinct=True))
        .annotate(lab_lessons=Count('email_lab_steps', filter=Q(email_lab_steps__lab__is_active=True), distinct=True))
        .order_by('display_order', 'title')
    )
    for item in published_paths:
        item.lessons += item.lab_lessons
    context = _learning_context(request, 'paths')
    context.update({
        'paths': published_paths,
        'learning_path_count': len(published_paths),
        'continue_path': None,
        'has_progress': False,
        'page_title': 'Learn to Spot Phishing',
    })
    return render(request, 'learn/paths.html', context)


@_participant_page
def modules(request):
    available_modules = LearningModule.objects.filter(
        is_published=True, path__is_published=True,
    ).select_related('path').order_by('path__display_order', 'path__title', 'display_order', 'title')
    context = _learning_context(request, 'modules')
    context.update({
        'modules': available_modules,
        'module_count': available_modules.count(),
        'published_lab_count': _visible_labs(request.user).count(),
        'page_title': 'Learning modules',
    })
    return render(request, 'learn/modules.html', context)


@_participant_page
def path_detail(request, slug):
    path = get_object_or_404(LearningPath, slug=slug, is_published=True)
    lessons = path.modules.filter(is_published=True)
    visible_lab_ids = _visible_labs(request.user).values_list('pk', flat=True)
    lab_steps = list(path.email_lab_steps.filter(
        lab_id__in=visible_lab_ids,
    ).select_related('lab').order_by('order'))

    lab_ids = [step.lab_id for step in lab_steps]
    attempts = LabAttempt.objects.filter(user=request.user, lab_id__in=lab_ids).only(
        'lab_id', 'status', 'score', 'is_scored', 'completed_at',
    ).order_by('-is_scored', '-completed_at', '-started_at')
    attempt_by_lab = {}
    for attempt in attempts:
        attempt_by_lab.setdefault(attempt.lab_id, attempt)

    threshold, medium_unlocked, hard_unlocked = _lab_unlock_state(request.user)
    section_specs = (
        (EmailLab.Difficulty.EASY, 'Easy', True),
        (EmailLab.Difficulty.MEDIUM, 'Medium', medium_unlocked),
        (EmailLab.Difficulty.HARD, 'Hard', hard_unlocked),
    )
    sections = []
    next_lab = None
    completed_count = 0
    earned_points = 0
    for difficulty, label, unlocked in section_specs:
        section_steps = [step for step in lab_steps if step.lab.difficulty == difficulty]
        section_completed = 0
        section_labs = []
        if unlocked:
            for step in section_steps:
                attempt = attempt_by_lab.get(step.lab_id)
                completed = bool(attempt and attempt.is_scored)
                in_progress = bool(attempt and attempt.status == LabAttempt.Status.IN_PROGRESS)
                if completed:
                    section_completed += 1
                    completed_count += 1
                    earned_points += attempt.score
                elif next_lab is None:
                    next_lab = step.lab
                section_labs.append({
                    'step': step,
                    'status': 'completed' if completed else 'in-progress' if in_progress else 'not-started',
                    'attempt': attempt,
                    'category': step.lab.category if completed else '',
                })
        sections.append({
            'key': difficulty,
            'label': label,
            'labs': section_labs,
            'count': len(section_steps),
            'completed': section_completed,
            'unlocked': unlocked,
            'locked': bool(section_steps and not unlocked),
            'open': False,
        })

    total_labs = len(lab_steps)
    active_section = next_lab.difficulty if next_lab else next(
        (section['key'] for section in reversed(sections) if section['unlocked'] and section['count']),
        None,
    )
    for section in sections:
        section['open'] = section['key'] == active_section
    progress_percent = round(completed_count * 100 / total_labs) if total_labs else 0
    all_complete = bool(total_labs and completed_count == total_labs)
    context = _learning_context(request, 'paths')
    context.update({
        'learning_path': path,
        'modules': lessons,
        'lab_count': total_labs,
        'lab_sections': sections,
        'completed_lab_count': completed_count,
        'earned_lab_points': earned_points,
        'progress_percent': progress_percent,
        'all_labs_complete': all_complete,
        'next_lab': next_lab,
        'unlock_threshold': threshold,
        'page_title': path.title,
    })
    return render(request, 'learn/path_detail.html', context)


@_participant_page
def module_detail(request, path_slug, module_slug):
    module = get_object_or_404(
        LearningModule.objects.select_related('path'),
        path__slug=path_slug,
        path__is_published=True,
        slug=module_slug,
        is_published=True,
    )
    context = _learning_context(request, 'modules')
    labs = _visible_labs(request.user).filter(learning_module=module).order_by('order', 'title')
    context.update({'module': module, 'labs': labs, 'page_title': module.title})
    return render(request, 'learn/module_detail.html', context)


def _visible_labs(user):
    membership = _participant_membership(user)
    labs = EmailLab.objects.filter(is_active=True).filter(
        Q(organization__isnull=True) |
        Q(organization=membership.organization if membership else None)
    )
    if membership:
        hidden = OrganizationEmailLabVisibility.objects.filter(
            organization=membership.organization, is_hidden=True,
        ).values_list('lab_id', flat=True)
        labs = labs.exclude(pk__in=hidden)
    return labs.select_related('learning_module').prefetch_related('links', 'attachments')


def _lab_unlock_state(user):
    threshold = getattr(settings, 'PHISHING_LAB_UNLOCK_THRESHOLD', 15)
    attempts = LabAttempt.objects.filter(user=user, is_scored=True)
    easy = attempts.filter(lab__difficulty=EmailLab.Difficulty.EASY).count()
    medium = attempts.filter(lab__difficulty=EmailLab.Difficulty.MEDIUM).count()
    return threshold, easy >= threshold, medium >= threshold


def _allow_lab_attempt_start(user, lab):
    key = f'lab-attempt-start:{user.pk}:{lab.pk}'
    try:
        if cache.add(key, 1, timeout=LAB_ATTEMPT_START_WINDOW_SECONDS):
            return True
        try:
            count = cache.incr(key)
        except ValueError:
            if cache.add(key, 1, timeout=LAB_ATTEMPT_START_WINDOW_SECONDS):
                return True
            count = cache.incr(key)
    except Exception:
        return False
    return count <= LAB_ATTEMPT_START_LIMIT


@_participant_page
def labs(request):
    context = _learning_context(request, 'modules')
    threshold, medium_unlocked, hard_unlocked = _lab_unlock_state(request.user)
    visible = _visible_labs(request.user)
    all_lab_count = visible.count()
    active_difficulty = request.GET.get('difficulty', 'all')
    if active_difficulty in EmailLab.Difficulty.values:
        visible = visible.filter(difficulty=active_difficulty)
    completed_ids = LabAttempt.objects.filter(user=request.user, is_scored=True).values_list('lab_id', flat=True)
    lab_count = visible.count()
    labs_page = Paginator(visible, 12).get_page(request.GET.get('page'))
    context.update({
        'labs': labs_page, 'labs_page': labs_page, 'lab_count': lab_count, 'all_lab_count': all_lab_count,
        'active_difficulty': active_difficulty,
        'unlock_threshold': threshold, 'medium_unlocked': medium_unlocked,
        'hard_unlocked': hard_unlocked, 'page_title': 'Email Safety Labs',
        'unseen_count': visible.exclude(pk__in=completed_ids).count(),
    })
    return render(request, 'learn/labs.html', context)


@_participant_page
def random_lab(request):
    difficulty = request.GET.get('difficulty', 'easy')
    if difficulty not in EmailLab.Difficulty.values:
        difficulty = 'easy'
    threshold, medium_unlocked, hard_unlocked = _lab_unlock_state(request.user)
    if difficulty == 'medium' and not medium_unlocked:
        difficulty = 'easy'
    if difficulty == 'hard' and not hard_unlocked:
        difficulty = 'medium' if medium_unlocked else 'easy'
    visible = _visible_labs(request.user).filter(difficulty=difficulty)
    completed = LabAttempt.objects.filter(user=request.user, is_scored=True).values_list('lab_id', flat=True)
    unseen = list(visible.exclude(pk__in=completed).values_list('slug', flat=True))
    candidates = unseen or list(visible.values_list('slug', flat=True))
    if not candidates:
        return redirect('learn:labs')
    return redirect('learn:lab-detail', slug=secrets.choice(candidates))


@_participant_page
def lab_detail(request, slug):
    lab = get_object_or_404(_visible_labs(request.user), slug=slug)
    threshold, medium_unlocked, hard_unlocked = _lab_unlock_state(request.user)
    if (lab.difficulty == 'medium' and not medium_unlocked) or (lab.difficulty == 'hard' and not hard_unlocked):
        return redirect('learn:labs')
    attempt = LabAttempt.objects.filter(user=request.user, lab=lab, status=LabAttempt.Status.IN_PROGRESS).first()
    if attempt is None:
        if not _allow_lab_attempt_start(request.user, lab):
            previous = LabAttempt.objects.filter(
                user=request.user,
                lab=lab,
                status=LabAttempt.Status.COMPLETED,
            ).order_by('-completed_at', '-pk').first()
            if previous:
                return redirect('learn:lab-result', attempt_id=previous.pk)
            return HttpResponse('Please try again later.', status=429)
        membership = _participant_membership(request.user)
        # A completed attempt can be retried, but only one result can ever earn points.
        attempt = LabAttempt.objects.create(
            user=request.user, lab=lab,
            organization=membership.organization if membership else None,
        )
    public_lab = {
        'title': lab.title, 'difficulty': lab.get_difficulty_display(),
        'category': lab.category,
        'sender_name': lab.sender_name, 'sender_email': lab.sender_email,
        'reply_to': lab.reply_to, 'recipient': lab.recipient,
        'subject': lab.subject, 'sent_at': lab.sent_at,
        'body_html': lab.body_html,
        'headers': {key: value for key, value in lab.header_summary.items() if key in {'spf','dkim','dmarc','return_path','received_chain'}},
        'links': [{'display_text': link.display_text, 'real_url': link.real_url} for link in lab.links.all()],
        'attachments': [{'name': attachment.name, 'file_type': attachment.file_type, 'size_label': attachment.size_label} for attachment in lab.attachments.all()],
    }
    context = _learning_context(request, 'modules')
    sign_choices = _lab_sign_choices(request.user, lab)
    verdict_choices = [('phishing', 'Phishing'), ('legitimate', 'Clean')]
    # Randomize display order per visit; submitted values and answer scoring remain fixed.
    secrets.SystemRandom().shuffle(verdict_choices)
    context.update({
        'lab': public_lab, 'attempt': attempt, 'lab_obj': lab,
        'hint_count': attempt.hints_used, 'page_title': lab.title,
        'flag_choices': EmailLabRedFlag.Element.choices,
        'sign_choices': sign_choices,
        'progress': _lab_progress(lab, request.user),
        'hint_cost': HINT_COST,
        'verdict_choices': verdict_choices,
    })
    return render(request, 'learn/lab_detail.html', context)


@_participant_page
def lab_hint(request, slug):
    if request.method != 'POST':
        return HttpResponseBadRequest()
    lab = get_object_or_404(_visible_labs(request.user), slug=slug)
    attempt = get_object_or_404(LabAttempt, user=request.user, lab=lab, status=LabAttempt.Status.IN_PROGRESS)
    if attempt.hints_used >= 3:
        return JsonResponse({'error': 'No more hints are available.'}, status=400)
    hint = lab.hints[attempt.hints_used] if attempt.hints_used < len(lab.hints) else 'Pause and verify the message through a contact method you already trust.'
    attempt.hints_used += 1
    attempt.save(update_fields=['hints_used'])
    return JsonResponse({'hint': hint, 'remaining': max(0, 3 - attempt.hints_used)})


@_participant_page
def lab_submit(request, slug):
    if request.method != 'POST':
        return HttpResponseBadRequest()
    lab = get_object_or_404(_visible_labs(request.user), slug=slug)
    limiter = f'lab-submit:{request.user.pk}:{lab.pk}'
    count = cache.get(limiter, 0)
    if count >= 12:
        return HttpResponse('Please wait a moment before trying again.', status=429)
    cache.set(limiter, count + 1, timeout=60)
    attempt = get_object_or_404(LabAttempt, user=request.user, lab=lab, status=LabAttempt.Status.IN_PROGRESS)
    verdict = request.POST.get('verdict', '')
    selected = request.POST.getlist('flag')
    sign_choices = _lab_sign_choices(request.user, lab)
    allowed_elements = {choice for choice, _ in EmailLabRedFlag.Element.choices}
    allowed_values = (
        {f'area:{element}' for element in allowed_elements}
        | allowed_elements  # accept previously rendered forms during a deploy
        | {sign['value'] for sign in sign_choices}
    )
    if verdict not in {'phishing', 'legitimate'} or any(item not in allowed_values for item in selected):
        return HttpResponseBadRequest('Invalid answer.')
    selected = list(dict.fromkeys(selected))
    uses_new_form = any(value.startswith(('cue:', 'area:', 'decoy:')) for value in selected)
    elapsed = max(0, min(3600, int(time.time() - attempt.started_at.timestamp())))
    score = score_lab_attempt(lab, verdict, selected, attempt.hints_used)
    membership = _participant_membership(request.user)
    try:
        with transaction.atomic():
            attempt.verdict = verdict
            attempt.flags_selected = selected
            attempt.flags_found = sorted(score.found_codes)
            attempt.false_flags = sorted(score.false_elements)
            attempt.score = score.total
            attempt.time_taken = elapsed
            attempt.status = LabAttempt.Status.COMPLETED
            attempt.completed_at = timezone.now()
            prior_scored = LabAttempt.objects.filter(user=request.user, lab=lab, is_scored=True).exists()
            attempt.is_scored = not prior_scored
            attempt.organization = membership.organization if membership else None
            attempt.save()
            for flag in lab.red_flags.all():
                LabFlagOutcome.objects.update_or_create(
                    attempt=attempt, red_flag=flag,
                    defaults={
                        'found': (
                            f'cue:{flag.code}' in selected
                            if uses_new_form
                            else flag.element in selected
                        ),
                    },
                )
    except IntegrityError:
        return HttpResponse('This lab attempt has already been submitted. Refresh to try it again.', status=409)
    learning = _learning_context(request, 'modules')
    points_before = max(0, learning['participant_points'] - (attempt.score if attempt.is_scored else 0))
    red_flags = list(lab.red_flags.all())
    context = {
        'lab': lab, 'attempt': attempt, 'score': score,
        'red_flags': red_flags, 'message_preview': _message_preview(lab, red_flags),
        'found_flag_count': sum(flag.code in score.found_codes for flag in red_flags),
        'correct': verdict == lab.correct_verdict,
        'selected_verdict_display': _verdict_label(verdict),
        'correct_verdict_display': _verdict_label(lab.correct_verdict),
        'points_before': points_before,
        'progress': _lab_progress(lab, request.user),
        **learning,
    }
    if request.headers.get('HX-Request') == 'true':
        return render(request, 'learn/_lab_feedback.html', context)
    return redirect('learn:lab-result', attempt_id=attempt.pk)


@_participant_page
def lab_result(request, attempt_id):
    attempt = get_object_or_404(
        LabAttempt.objects.select_related('lab').prefetch_related('lab__red_flags'),
        pk=attempt_id, user=request.user, status=LabAttempt.Status.COMPLETED,
    )
    from .scoring import LabScore
    score = LabScore(
        total=attempt.score, verdict_correct=attempt.verdict == attempt.lab.correct_verdict,
        found_codes=frozenset(attempt.flags_found), missed_codes=frozenset(),
        false_elements=frozenset(attempt.false_flags),
    )
    red_flags = list(attempt.lab.red_flags.all())
    return render(request, 'learn/lab_result.html', {
        'lab': attempt.lab, 'attempt': attempt, 'score': score,
        'red_flags': red_flags, 'message_preview': _message_preview(attempt.lab, red_flags),
        'found_flag_count': sum(flag.code in score.found_codes for flag in red_flags),
        'correct': score.verdict_correct,
        'selected_verdict_display': _verdict_label(attempt.verdict),
        'correct_verdict_display': _verdict_label(attempt.lab.correct_verdict),
        'page_title': 'Lab feedback', 'progress': _lab_progress(attempt.lab, request.user), **_learning_context(request, 'modules'),
    })


def _lab_progress(lab, user=None):
    step = lab.path_steps.filter(path__is_published=True).select_related('path').first()
    if step:
        total = step.path.email_lab_steps.filter(lab__is_active=True).count()
        if total:
            return {'current': step.order, 'total': total}
    if user is None:
        return None
    visible = _visible_labs(user).order_by('difficulty', 'order', 'title')
    lab_ids = list(visible.values_list('pk', flat=True))
    try:
        current = lab_ids.index(lab.pk) + 1
    except ValueError:
        return None
    return {'current': current, 'total': len(lab_ids)}


def _message_preview(lab, flags):
    email_parts = lab.sender_email.rsplit('@', 1)
    sender_flags = [flag for flag in flags if flag.element == 'sender']
    body_flags = [flag for flag in flags if flag.element == 'body']
    body = re.sub(r'\s+', ' ', strip_tags(lab.body_html.replace('</p>', ' '))).strip()
    annotations = [(text, flag.code) for flag in body_flags for text in flag.highlight_texts if text]
    if not annotations and body_flags and body:
        annotations = [(body, body_flags[0].code)]
    parts, cursor = [], 0
    while cursor < len(body):
        matches = [(body.find(text, cursor), text, code) for text, code in annotations]
        matches = [match for match in matches if match[0] >= 0]
        if not matches:
            parts.append({'text': body[cursor:]})
            break
        pos, text, code = min(matches, key=lambda item: item[0])
        if pos > cursor:
            parts.append({'text': body[cursor:pos]})
        parts.append({'text': text, 'flag_code': code})
        cursor = pos + len(text)
    if not body:
        parts = [{'text': ''}]
    return {
        'sender_local': email_parts[0] if len(email_parts) == 2 else lab.sender_email,
        'sender_domain': email_parts[1] if len(email_parts) == 2 else '',
        'sender_flag': sender_flags[0] if sender_flags else None,
        'body_parts': parts,
        'link_flag': next((flag for flag in flags if flag.element == 'link'), None),
    }


@_participant_page
def coming_soon(request, section='learning'):
    if section == 'modules':
        return redirect('learn:modules')
    context = _learning_context(request, '')
    context.update({
        'section_title': section.replace('-', ' ').title(),
        'page_title': 'Coming soon',
    })
    return render(request, 'learn/coming_soon.html', context)
