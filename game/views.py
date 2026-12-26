from datetime import datetime, time, timedelta
from functools import wraps
import hashlib
import secrets
import string

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Max, Q, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import UserProfile

from .forms import (
    DashboardParticipantForm,
    ExistingParticipantForm,
    ParticipantDetailsForm,
    TeamEditForm,
    TeamForm,
    TrainingScheduleForm,
    WorkspaceForm,
)
from .notification_feed import (
    get_notification_feed,
    group_notification_items,
    notification_detail_context,
)
from .models import (
    AttemptRedFlag,
    Organization,
    OrganizationMembership,
    Plan,
    Scenario,
    ScenarioAttempt,
    Team,
    TrainingNotification,
    TrainingSchedule,
    TrainingRound,
    TrainingRoundScenario,
    WeeklyLeaderboardReset,
)

User = get_user_model()


def _participant_membership(user):
    return (OrganizationMembership.objects.filter(
        user=user, is_active=True, role=OrganizationMembership.Role.PARTICIPANT,
    ).select_related('organization').order_by('joined_at').first())


def player_context(request):
    membership = _participant_membership(request.user)
    from learn.models import LabAttempt
    lab_attempts = LabAttempt.objects.filter(user=request.user, is_scored=True)
    lab_points = lab_attempts.aggregate(points=Sum('score'))['points'] or 0
    if membership is None:
        active_days = set(lab_attempts.exclude(completed_at__isnull=True).annotate(
            day=TruncDate('completed_at'),
        ).values_list('day', flat=True).distinct())
        streak = 0
        cursor = timezone.localdate()
        while cursor in active_days:
            streak += 1
            cursor -= timedelta(days=1)
        return {'membership': None, 'team': None, 'points': lab_points, 'streak': streak, 'rank': None}
    attempts = ScenarioAttempt.objects.filter(user=request.user)
    points = attempts.filter(answer=F('scenario__kind')).values('scenario_id').distinct().count() + lab_points
    team = Team.objects.filter(memberships__membership=membership).first()
    rows = _leaderboard_rows(membership.organization, team)
    rank = next((row['rank'] for row in rows if row['user_id'] == request.user.pk), None)
    active_days = set(attempts.annotate(day=TruncDate('submitted_at')).values_list('day', flat=True).distinct())
    active_days.update(lab_attempts.exclude(completed_at__isnull=True).annotate(
        day=TruncDate('completed_at'),
    ).values_list('day', flat=True).distinct())
    streak = 0
    cursor = timezone.localdate()
    while cursor in active_days:
        streak += 1
        cursor -= timedelta(days=1)
    return {'membership': membership, 'team': team, 'points': points, 'streak': streak, 'rank': rank}


@login_required
def player_home(request):
    if request.user.is_staff:
        return redirect('game:dashboard')
    context = player_context(request)
    context.update({
        'active_nav': 'home',
        'initial_template': 'game/player/partials/home.html',
        'page_title': 'Practice | Clickwise',
        'participant_points': context['points'],
        'participant_streak': context['streak'],
    })
    return render(request, 'game/player/app.html', context)


@login_required
def player_play_page(request):
    if request.user.is_staff:
        return redirect('game:dashboard')
    context = player_context(request)
    membership = context['membership']
    context.update({
        'active_nav': 'play',
        'page_title': 'Play | Clickwise',
        'participant_points': context['points'],
        'participant_streak': context['streak'],
    })
    training_round, scenario, state = _active_round(request, membership) if membership else (None, None, {})
    if not training_round or not scenario:
        context.update({
            'initial_template': 'game/player/partials/empty.html',
            'message': 'Start a round from Home when you are ready to play.',
        })
    else:
        attempt = ScenarioAttempt.objects.filter(user=request.user, scenario=scenario).first()
        if attempt:
            context.update({
                'initial_template': 'game/player/partials/feedback.html',
                'attempt': attempt,
                'correct': attempt.was_correct,
                'flags': list(scenario.red_flag_links.select_related('red_flag').all()),
                'index': state['index'] + 1,
                'total': len(state['scenario_ids']),
            })
        else:
            context.update({
                'initial_template': 'game/player/partials/play.html',
                'scenario': scenario,
                'index': state['index'] + 1,
                'total': len(state['scenario_ids']),
            })
    return render(request, 'game/player/app.html', context)


@login_required
@require_POST
def start_round(request):
    membership = _participant_membership(request.user)
    if membership is None:
        return render(request, 'game/player/partials/empty.html', {'message': 'Ask your workspace admin to add you to a team before playing.'})

    active_round = TrainingRound.objects.filter(
        membership=membership,
        status=TrainingRound.Status.IN_PROGRESS,
    ).first()
    if active_round:
        assigned_scenarios = list(
            active_round.scenario_assignments.select_related('scenario')
            .order_by('position')
        )
        if not assigned_scenarios:
            # Preserve the active selection for sessions created before
            # scenario assignments were persisted on the round.
            legacy_state = request.session.get('player_round') or {}
            legacy_ids = legacy_state.get('scenario_ids')
            if (
                legacy_state.get('round_id') == active_round.pk
                and isinstance(legacy_ids, list)
                and 0 < len(legacy_ids) <= 10
                and all(type(scenario_id) is int for scenario_id in legacy_ids)
                and len(set(legacy_ids)) == len(legacy_ids)
            ):
                scenarios_by_id = {
                    scenario.pk: scenario
                    for scenario in Scenario.objects.filter(
                        pk__in=legacy_ids,
                        organization=membership.organization,
                        status=Scenario.Status.LIVE,
                    )
                }
                if set(scenarios_by_id) == set(legacy_ids):
                    try:
                        with transaction.atomic():
                            TrainingRoundScenario.objects.bulk_create([
                                TrainingRoundScenario(
                                    training_round=active_round,
                                    scenario=scenarios_by_id[scenario_id],
                                    position=position,
                                )
                                for position, scenario_id in enumerate(legacy_ids)
                            ])
                    except IntegrityError:
                        # A parallel request may have completed the backfill.
                        pass
                    assigned_scenarios = list(
                        active_round.scenario_assignments.select_related('scenario')
                        .order_by('position')
                    )
        if assigned_scenarios:
            state = request.session.get('player_round') or {}
            scenario_ids = [item.scenario_id for item in assigned_scenarios]
            if state.get('round_id') == active_round.pk and state.get('scenario_ids') == scenario_ids:
                index = state.get('index', 0)
                if not isinstance(index, int) or not 0 <= index < len(assigned_scenarios):
                    index = 0
            else:
                answered_ids = set(ScenarioAttempt.objects.filter(
                    user=request.user,
                    scenario_id__in=scenario_ids,
                ).values_list('scenario_id', flat=True))
                index = next((
                    position for position, item in enumerate(assigned_scenarios)
                    if item.scenario_id not in answered_ids
                ), len(assigned_scenarios))

            if index < len(assigned_scenarios):
                request.session['player_round'] = {
                    'round_id': active_round.pk,
                    'scenario_ids': scenario_ids,
                    'index': index,
                    'shown_at': timezone.now().isoformat(),
                }
                scenario = assigned_scenarios[index].scenario
                attempt = ScenarioAttempt.objects.filter(
                    user=request.user, scenario=scenario,
                ).first()
                if attempt:
                    return _render_feedback(request, attempt, request.session['player_round'])
                return _render_current_play(request, membership, scenario)

            active_round.status = TrainingRound.Status.COMPLETED
            active_round.completed_at = timezone.now()
            active_round.save(update_fields=('status', 'completed_at'))
        else:
            # Retire rounds created before assignments were persisted.
            active_round.status = TrainingRound.Status.ABANDONED
            active_round.save(update_fields=('status',))

    available = list(Scenario.objects.filter(
        organization=membership.organization, status=Scenario.Status.LIVE,
    ).exclude(attempts__user=request.user).order_by().distinct())
    if not available:
        message = "You've cleared the library! Check back when your workspace adds more emails." if Scenario.objects.filter(organization=membership.organization, status=Scenario.Status.LIVE).exists() else 'No practice emails are available yet.'
        return render(request, 'game/player/partials/empty.html', {'message': message})
    secrets.SystemRandom().shuffle(available)
    selected = available[:10]
    round_number = (TrainingRound.objects.filter(membership=membership).aggregate(value=Coalesce(Max('round_number'), 0))['value'] or 0) + 1
    try:
        with transaction.atomic():
            training_round = TrainingRound.objects.create(
                membership=membership,
                round_number=round_number,
            )
            TrainingRoundScenario.objects.bulk_create([
                TrainingRoundScenario(
                    training_round=training_round,
                    scenario=scenario,
                    position=position,
                )
                for position, scenario in enumerate(selected)
            ])
    except IntegrityError:
        # A parallel start request may have created the active round first.
        training_round = TrainingRound.objects.filter(
            membership=membership,
            status=TrainingRound.Status.IN_PROGRESS,
        ).first()
        if training_round is None:
            raise
        selected = [item.scenario for item in (
            training_round.scenario_assignments.select_related('scenario')
            .order_by('position')
        )]
        if not selected:
            raise
    request.session['player_round'] = {
        'round_id': training_round.pk,
        'scenario_ids': [s.pk for s in selected],
        'index': 0,
        'shown_at': timezone.now().isoformat(),
    }
    return _render_current_play(request, membership, selected[0])


def _active_round(request, membership):
    state = request.session.get('player_round') or {}
    training_round = TrainingRound.objects.filter(
        pk=state.get('round_id'), membership=membership,
        status=TrainingRound.Status.IN_PROGRESS,
    ).first()
    ids = state.get('scenario_ids') or []
    assigned_ids = list(
        training_round.scenario_assignments.order_by('position')
        .values_list('scenario_id', flat=True)
    ) if training_round else []
    if assigned_ids and ids != assigned_ids:
        ids = assigned_ids
        state['scenario_ids'] = assigned_ids
        request.session['player_round'] = state
    index = state.get('index', -1)
    if not training_round or not isinstance(index, int) or index < 0 or index >= len(ids):
        return None, None, state
    scenario = Scenario.objects.filter(
        pk=ids[index], organization=membership.organization,
        status=Scenario.Status.LIVE,
    ).first()
    return training_round, scenario, state


def _render_current_play(request, membership, scenario):
    state = request.session['player_round']
    return render(request, 'game/player/partials/play.html', {
        'scenario': scenario,
        'index': state['index'] + 1,
        'total': len(state['scenario_ids']),
    })


@login_required
def current_play(request):
    membership = _participant_membership(request.user)
    if not membership:
        return render(request, 'game/player/partials/empty.html', {'message': 'Join a workspace team to start playing.'})
    training_round, scenario, state = _active_round(request, membership)
    if not training_round or not scenario:
        return render(request, 'game/player/partials/empty.html', {'message': 'Start a new round from Home.'})
    existing = ScenarioAttempt.objects.filter(user=request.user, scenario=scenario).first()
    if existing:
        return _render_feedback(request, existing, state)
    return _render_current_play(request, membership, scenario)


def _render_feedback(request, attempt, state):
    flags = list(attempt.scenario.red_flag_links.select_related('red_flag').all())
    return render(request, 'game/player/partials/feedback.html', {
        'attempt': attempt,
        'correct': attempt.was_correct,
        'flags': flags,
        'index': state.get('index', 0) + 1,
        'total': len(state.get('scenario_ids', [])),
    })


@login_required
@require_POST
def submit_answer(request):
    membership = _participant_membership(request.user)
    answer = request.POST.get('answer')
    if answer not in ScenarioAttempt.Answer.values:
        return render(request, 'game/player/partials/error.html', {'message': 'Choose Phishing or Legit to continue.'}, status=400)
    if not membership:
        return render(request, 'game/player/partials/error.html', {'message': 'Join a workspace team before playing.'}, status=403)
    training_round, scenario, state = _active_round(request, membership)
    if not training_round or not scenario:
        return render(request, 'game/player/partials/error.html', {'message': 'This round has ended. Start a new one from Home.'}, status=409)
    if ScenarioAttempt.objects.filter(user=request.user, scenario=scenario).exists():
        return render(request, 'game/player/partials/error.html', {'message': 'This email has already been answered. Points can only be earned once.'}, status=409)
    try:
        with transaction.atomic():
            attempt = ScenarioAttempt.objects.create(
                user=request.user, training_round=training_round, scenario=scenario,
                answer=answer, response_time_ms=0,
            )
    except IntegrityError:
        return render(request, 'game/player/partials/error.html', {'message': 'This email has already been answered.'}, status=409)
    return _render_feedback(request, attempt, state)


@login_required
@require_POST
def next_player_screen(request):
    membership = _participant_membership(request.user)
    if not membership:
        return render(request, 'game/player/partials/empty.html', {'message': 'Join a workspace team to continue.'})
    training_round, scenario, state = _active_round(request, membership)
    if not training_round or not scenario or not ScenarioAttempt.objects.filter(user=request.user, scenario=scenario).exists():
        return render(request, 'game/player/partials/error.html', {'message': 'Answer the current email before continuing.'}, status=409)
    state['index'] += 1
    if state['index'] >= len(state['scenario_ids']):
        training_round.status = TrainingRound.Status.COMPLETED
        training_round.completed_at = timezone.now()
        training_round.save(update_fields=('status', 'completed_at'))
        request.session.pop('player_round', None)
        attempts = list(training_round.attempts.select_related('scenario').all())
        score = sum(item.was_correct for item in attempts)
        points = ScenarioAttempt.objects.filter(user=request.user, answer=F('scenario__kind')).values('scenario_id').distinct().count()
        team = Team.objects.filter(memberships__membership=membership).first()
        rows = _leaderboard_rows(membership.organization, team)
        rank = next((row['rank'] for row in rows if row['user_id'] == request.user.pk), None)
        return render(request, 'game/player/partials/summary.html', {
            'score': score, 'total': len(attempts), 'points': sum(item.was_correct for item in attempts),
            'missed': [item.scenario for item in attempts if not item.was_correct], 'rank': rank,
        })
    state['shown_at'] = timezone.now().isoformat()
    request.session['player_round'] = state
    scenario = Scenario.objects.filter(pk=state['scenario_ids'][state['index']], organization=membership.organization, status=Scenario.Status.LIVE).first()
    if not scenario:
        return render(request, 'game/player/partials/error.html', {'message': 'This email is no longer available.'}, status=409)
    return _render_current_play(request, membership, scenario)


@login_required
def player_league(request):
    membership = _participant_membership(request.user)
    team = Team.objects.filter(memberships__membership=membership).first() if membership else None
    period = request.GET.get('period') == 'all'
    today = timezone.localdate()
    since = None if period else _day_start(today - timedelta(days=today.weekday()))
    if since:
        reset = team.weekly_leaderboard_resets.first() if team else None
        if reset and reset.reset_at > since:
            since = reset.reset_at
    rows = _leaderboard_rows(membership.organization, team, since) if membership and team and not team.league_hidden else []
    for row in rows:
        row['is_current_user'] = row['user_id'] == request.user.pk
    leaderboard_page = Paginator(rows, 25).get_page(request.GET.get('page'))
    return render(request, 'game/player/partials/league.html', {
        'rows': leaderboard_page, 'leaderboard_page': leaderboard_page, 'period': 'all' if period else 'weekly',
        'hidden': bool(team and team.league_hidden), 'team': team,
    })


@login_required
def player_league_page(request):
    if request.user.is_staff:
        return redirect('game:dashboard')
    membership = _participant_membership(request.user)
    team = Team.objects.filter(memberships__membership=membership).first() if membership else None
    period = request.GET.get('period') == 'all'
    today = timezone.localdate()
    since = None if period else _day_start(today - timedelta(days=today.weekday()))
    if since and team:
        reset = team.weekly_leaderboard_resets.first()
        if reset and reset.reset_at > since:
            since = reset.reset_at
    rows = _leaderboard_rows(membership.organization, team, since) if membership and team and not team.league_hidden else []
    for row in rows:
        row['is_current_user'] = row['user_id'] == request.user.pk
    leaderboard_page = Paginator(rows, 25).get_page(request.GET.get('page'))
    context = player_context(request)
    context.update({
        'rows': leaderboard_page, 'leaderboard_page': leaderboard_page, 'period': 'all' if period else 'weekly',
        'hidden': bool(team and team.league_hidden), 'team': team,
        'active_nav': 'league', 'initial_template': 'game/player/partials/league.html',
        'page_title': 'League | Clickwise',
        'participant_points': context['points'], 'participant_streak': context['streak'],
    })
    return render(request, 'game/player/app.html', context)


@login_required
def player_summary(request):
    membership = _participant_membership(request.user)
    if membership is None:
        return render(request, 'game/player/partials/empty.html', {'message': 'Join a workspace team to see your round summaries.'})
    training_round = TrainingRound.objects.filter(
        membership=membership, status=TrainingRound.Status.COMPLETED,
    ).first()
    if training_round is None:
        return render(request, 'game/player/partials/empty.html', {'message': 'Complete a round to see your summary.'})
    attempts = list(training_round.attempts.select_related('scenario').all())
    team = Team.objects.filter(memberships__membership=membership).first()
    rows = _leaderboard_rows(membership.organization, team)
    rank = next((row['rank'] for row in rows if row['user_id'] == request.user.pk), None)
    return render(request, 'game/player/partials/summary.html', {
        'score': sum(item.was_correct for item in attempts),
        'total': len(attempts),
        'points': sum(item.was_correct for item in attempts),
        'missed': [item.scenario for item in attempts if not item.was_correct],
        'rank': rank,
    })


@login_required
@require_POST
def join_team(request):
    raw_code = request.POST.get('join_code', '').strip().upper()
    if len(raw_code) != 16 or not raw_code.isalnum():
        return render(request, 'game/player/partials/error.html', {'message': 'Enter a valid 16-character team code.'}, status=400)
    digest = hashlib.sha256(raw_code.encode()).hexdigest()
    team = Team.objects.select_related('organization').filter(join_code_digest=digest).first()
    if not team:
        return render(request, 'game/player/partials/error.html', {'message': 'That team code was not found. Check it and try again.'}, status=404)
    existing = OrganizationMembership.objects.filter(user=request.user, is_active=True).exclude(organization=team.organization).first()
    if existing:
        return render(request, 'game/player/partials/error.html', {'message': 'Your account is already connected to a different workspace.'}, status=409)
    membership, _ = OrganizationMembership.objects.get_or_create(
        organization=team.organization, user=request.user,
        defaults={'role': OrganizationMembership.Role.PARTICIPANT},
    )
    if membership.role != OrganizationMembership.Role.PARTICIPANT:
        return render(request, 'game/player/partials/error.html', {'message': 'This account cannot join a participant team.'}, status=403)
    if not membership.is_active:
        membership.is_active = True
        membership.save(update_fields=('is_active',))
    TeamMembership.objects.get_or_create(team=team, membership=membership)
    return render(request, 'game/player/partials/joined.html', {'team': team})


SECTION_DETAILS = {
    'reports': ('Reports', 'Explore team performance and see where more phishing practice can help.'),
    'scenarios': ('Scenarios', 'Create and review the email examples used in Spot the Phish.'),
    'participants': ('Participants', 'Invite people and organize them into teams.'),
    'campaigns': ('Campaigns', 'Prepare a future live email campaign for your organization.'),
    'library': ('Learning library', 'Browse short lessons that help people pause and spot red flags.'),
    'settings': ('Settings', 'Manage organization preferences and your workspace.'),
    'support': ('Support', 'Get help with your Clickwise workspace.'),
    'plan': ('Free plan', 'Review your current plan and workspace seat limit.'),
}


def staff_required(view):
    @wraps(view)
    def wrapped_view(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return login_required(wrapped_view)


def _display_name(user):
    return user.get_full_name().strip() or user.get_username()


def _greeting():
    hour = timezone.localtime().hour
    if hour < 12:
        return 'Good morning'
    if hour < 18:
        return 'Good afternoon'
    return 'Good evening'


def _day_start(day):
    return timezone.make_aware(
        datetime.combine(day, time.min),
        timezone.get_current_timezone(),
    )


def _participation_series(organization, today, days):
    first_day = today - timedelta(days=days - 1)
    daily_rounds = (
        TrainingRound.objects
        .filter(
            membership__organization=organization,
            status=TrainingRound.Status.COMPLETED,
        )
        .annotate(activity_at=Coalesce('completed_at', 'started_at'))
        .filter(
            activity_at__gte=_day_start(first_day),
            activity_at__lt=_day_start(today + timedelta(days=1)),
        )
        .annotate(
            day=TruncDate('activity_at', tzinfo=timezone.get_current_timezone())
        )
        .values('day')
        .annotate(value=Count('pk'))
    )
    counts_by_day = {row['day']: row['value'] for row in daily_rounds}
    return [
        {
            'date': (first_day + timedelta(days=offset)).isoformat(),
            'value': counts_by_day.get(first_day + timedelta(days=offset), 0),
        }
        for offset in range(days)
    ]


def _missed_flag_series(organization, start, end):
    rows = (
        AttemptRedFlag.objects
        .filter(
            attempt__training_round__membership__organization=organization,
            attempt__submitted_at__gte=_day_start(start),
            attempt__submitted_at__lt=_day_start(end),
            detected=False,
        )
        .values('scenario_red_flag__red_flag__label')
        .annotate(count=Count('pk'))
        .order_by('-count', 'scenario_red_flag__red_flag__label')
    )
    total = sum(row['count'] for row in rows)
    if not total:
        return []
    return [
        {
            'label': row['scenario_red_flag__red_flag__label'],
            'value': round(row['count'] * 100 / total, 1),
        }
        for row in rows
    ]


def _dashboard_context(user):
    membership = (
        OrganizationMembership.objects
        .filter(
            user=user,
            is_active=True,
            role=OrganizationMembership.Role.ADMIN,
        )
        .select_related('organization__plan')
        .order_by('organization__name', 'organization_id')
        .first()
    )
    organization = membership.organization if membership else None
    stats = {
        'total_users': 0,
        'new_users': 0,
        'leagues_created': 0,
        'participants': 0,
        'participants_added': 0,
        'seats_used': 0,
        'scenarios': 0,
        'phishing_scenarios': 0,
        'legitimate_scenarios': 0,
        'rounds': 0,
        'correct': 0,
        'missed': 0,
        'lab_completions': 0,
        'lab_points': 0,
        'lab_accuracy': None,
    }
    today = timezone.localdate()
    month_start = today.replace(day=1)
    if organization is not None:
        participant_memberships = OrganizationMembership.objects.filter(
            organization=organization,
            is_active=True,
            role=OrganizationMembership.Role.PARTICIPANT,
        )
        stats.update({
            'total_users': participant_memberships.count(),
            'new_users': participant_memberships.filter(
                joined_at__gte=_day_start(month_start),
                joined_at__lt=_day_start(today + timedelta(days=1)),
            ).count(),
        })

    from learn.models import LabAttempt
    lab_attempts = LabAttempt.objects.filter(organization=organization, is_scored=True)
    lab_aggregate = lab_attempts.aggregate(
        completions=Count('pk'),
        points=Sum('score'),
        correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
    )
    stats['lab_completions'] = lab_aggregate['completions'] or 0
    stats['lab_points'] = lab_aggregate['points'] or 0
    if stats['lab_completions']:
        stats['lab_accuracy'] = round(lab_aggregate['correct'] * 100 / stats['lab_completions'], 1)
    data = {
        'scenarios': [],
        'recent_activity': [],
        'participation': {'weekly': [], 'monthly': []},
        'missed_flags': {'this-month': [], 'last-month': []},
    }
    if organization is None:
        return organization, stats, data

    previous_month_end = month_start - timedelta(days=1)
    previous_month_start = previous_month_end.replace(day=1)
    memberships = OrganizationMembership.objects.filter(
        organization=organization,
        is_active=True,
    )
    month_start_at = _day_start(month_start)
    tomorrow_start_at = _day_start(today + timedelta(days=1))
    participants = memberships.filter(role=OrganizationMembership.Role.PARTICIPANT)
    stats.update({
        'participants': participants.count(),
        'participants_added': participants.filter(
            joined_at__gte=month_start_at,
            joined_at__lt=tomorrow_start_at,
        ).count(),
        'seats_used': memberships.count(),
        'leagues_created': Team.objects.filter(organization=organization).count(),
    })

    scenario_rows = (
        Scenario.objects
        .filter(organization=organization)
        .select_related('category')
        .annotate(
            attempt_count=Count('attempts', distinct=True),
            average_response=Avg('attempts__response_time_ms'),
        )
    )
    scenarios = list(scenario_rows)
    stats.update({
        'scenarios': len(scenarios),
        'phishing_scenarios': sum(
            scenario.kind == Scenario.Kind.PHISHING for scenario in scenarios
        ),
        'legitimate_scenarios': sum(
            scenario.kind == Scenario.Kind.LEGITIMATE for scenario in scenarios
        ),
    })
    data['scenarios'] = [
        {
            'title': scenario.title,
            'category': scenario.category.name,
            'kind': scenario.get_kind_display(),
            'status': scenario.get_status_display(),
            'response': (
                f'{max(1, round(scenario.average_response / 1000))}s'
                if scenario.average_response is not None
                else '—'
            ),
            'attempts': scenario.attempt_count,
        }
        for scenario in scenarios
    ]

    completed_rounds = TrainingRound.objects.filter(
        membership__organization=organization,
        status=TrainingRound.Status.COMPLETED,
    )
    stats['rounds'] = completed_rounds.count()
    attempt_totals = ScenarioAttempt.objects.filter(
        training_round__membership__organization=organization,
    ).aggregate(
        correct=Count('pk', filter=Q(answer=F('scenario__kind'))),
        missed=Count('pk', filter=~Q(answer=F('scenario__kind'))),
    )
    stats['correct'] = attempt_totals['correct']
    stats['missed'] = attempt_totals['missed']

    recent_rounds = (
        completed_rounds
        .annotate(
            attempt_count=Count('attempts', distinct=True),
            correct_count=Count(
                'attempts',
                filter=Q(attempts__answer=F('attempts__scenario__kind')),
                distinct=True,
            ),
        )
        .filter(attempt_count__gt=0)
        .select_related('membership__user')
        .prefetch_related('membership__team_assignments__team')
        .order_by('-completed_at', '-pk')[:5]
    )
    activity = [
        {
            'name': training_round.membership.user.get_full_name().strip()
            or training_round.membership.user.get_username(),
            'item': f'Round {training_round.round_number}',
            'result': f'{training_round.correct_count}/{training_round.attempt_count}',
            'points': training_round.correct_count,
            'occurred_at': training_round.completed_at or training_round.started_at,
            'kind': 'Practice round',
            'outcome': (
                'correct' if training_round.correct_count == training_round.attempt_count
                else 'incorrect' if training_round.correct_count == 0
                else 'partial'
            ),
        }
        for training_round in recent_rounds
    ]
    recent_labs = (
        lab_attempts.select_related('user', 'lab')
        .order_by('-completed_at', '-pk')[:5]
    )
    activity.extend({
        'name': attempt.user.get_full_name().strip() or attempt.user.get_username(),
        'item': attempt.lab.title,
        'result': 'Correct' if attempt.verdict == attempt.lab.correct_verdict else 'Incorrect',
        'points': attempt.score,
        'occurred_at': attempt.completed_at or attempt.started_at,
        'kind': 'Email Safety Lab',
        'outcome': 'correct' if attempt.verdict == attempt.lab.correct_verdict else 'incorrect',
    } for attempt in recent_labs)
    data['recent_activity'] = sorted(
        activity,
        key=lambda row: (row['occurred_at'], row['item']),
        reverse=True,
    )[:5]

    monthly_series = _participation_series(organization, today, 30)
    data['participation'] = {
        'weekly': monthly_series[-7:],
        'monthly': monthly_series,
    }
    this_month_flags = _missed_flag_series(
        organization,
        month_start,
        today + timedelta(days=1),
    )
    last_month_flags = _missed_flag_series(
        organization,
        previous_month_start,
        month_start,
    )
    data['missed_flags'] = {
        'this-month': this_month_flags,
        'last-month': last_month_flags,
    }
    return organization, stats, data


@staff_required
def dashboard(request):
    organization, stats, dashboard_data = _dashboard_context(request.user)
    return _dashboard_response(
        request,
        organization,
        stats,
        create_form=TeamForm(organization=organization) if organization else None,
        workspace_form=WorkspaceForm() if organization is None else None,
        participant_form=DashboardParticipantForm() if organization else None,
    )


@staff_required
@require_POST
def create_workspace(request):
    if OrganizationMembership.objects.filter(
        user=request.user,
        role=OrganizationMembership.Role.ADMIN,
        is_active=True,
    ).exists():
        messages.info(request, 'This account already has an admin workspace.')
        return redirect('game:dashboard')

    form = WorkspaceForm(request.POST)
    if not form.is_valid():
        _, stats, _ = _dashboard_context(request.user)
        return _dashboard_response(
            request,
            None,
            stats,
            workspace_form=form,
        )

    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.pk)
        existing_admin_membership = OrganizationMembership.objects.filter(
            user=request.user,
            role=OrganizationMembership.Role.ADMIN,
            is_active=True,
        ).exists()
        if existing_admin_membership:
            messages.info(request, 'This account already has an admin workspace.')
            return redirect('game:dashboard')

        plan = Plan.objects.filter(code='free', is_active=True).first()
        if plan is None:
            form.add_error(None, 'No active Free plan is available for a workspace.')
            _, stats, _ = _dashboard_context(request.user)
            return _dashboard_response(
                request,
                None,
                stats,
                workspace_form=form,
            )

        organization = form.save(commit=False)
        organization.plan = plan
        organization.created_by = request.user
        organization.save()
        OrganizationMembership.objects.create(
            organization=organization,
            user=request.user,
            role=OrganizationMembership.Role.ADMIN,
            is_active=True,
        )

    messages.success(request, 'Workspace created. You can now add users and teams.')
    return redirect('game:dashboard')


@staff_required
@require_POST
def create_participant(request):
    organization = _admin_organization(request.user)
    form = DashboardParticipantForm(request.POST)
    if _workspace_member_limit_reached(organization):
        form.add_error(None, 'This workspace has reached its member limit.')
        _, stats, _ = _dashboard_context(request.user)
        return _dashboard_response(
            request,
            organization,
            stats,
            participant_form=form,
        )

    if form.is_valid():
        try:
            with transaction.atomic():
                user = form.save(commit=False)
                user.email = form.cleaned_data['email']
                user.save()
                UserProfile.objects.create(
                    user=user,
                    middle_name=form.cleaned_data['middle_name'],
                )
                OrganizationMembership.objects.create(
                    organization=organization,
                    user=user,
                    role=OrganizationMembership.Role.PARTICIPANT,
                    is_active=True,
                )
        except IntegrityError:
            form.add_error(
                'username',
                'That username was just created by another request. Try another one.',
            )
        else:
            messages.success(request, f'{user.get_full_name()} was added to this workspace.')
            return redirect('game:dashboard')

    dashboard_organization, stats, _ = _dashboard_context(request.user)
    return _dashboard_response(
        request,
        dashboard_organization,
        stats,
        participant_form=form,
    )


@staff_required
@require_POST
def attach_existing_participant(request):
    organization = _admin_organization(request.user)
    form = ExistingParticipantForm(request.POST)
    if _workspace_member_limit_reached(organization):
        form.add_error(None, 'This workspace has reached its member limit.')
        _, stats, _ = _dashboard_context(request.user)
        return _dashboard_response(
            request,
            organization,
            stats,
            existing_participant_form=form,
        )

    if form.is_valid():
        user = form.cleaned_data['user']
        try:
            with transaction.atomic():
                OrganizationMembership.objects.create(
                    organization=organization,
                    user=user,
                    role=OrganizationMembership.Role.PARTICIPANT,
                    is_active=True,
                )
        except IntegrityError:
            form.add_error('user', 'This account has already been assigned to a workspace.')
        else:
            messages.success(
                request,
                f'{user.get_full_name().strip() or user.get_username()} was added to this workspace.',
            )
            return redirect('game:dashboard')

    dashboard_organization, stats, _ = _dashboard_context(request.user)
    return _dashboard_response(
        request,
        dashboard_organization,
        stats,
        existing_participant_form=form,
    )


def _admin_organization(user):
    membership = (
        OrganizationMembership.objects
        .filter(
            user=user,
            is_active=True,
            role=OrganizationMembership.Role.ADMIN,
        )
        .select_related('organization__plan')
        .order_by('organization__name', 'organization_id')
        .first()
    )
    if membership is None:
        raise Http404
    return membership.organization


@staff_required
def training_schedules(request):
    from .tasks import dispatch_training_notifications

    organization = _admin_organization(request.user)
    action = request.POST.get('action') if request.method == 'POST' else None
    if request.method == 'POST' and action in {'cancel', 'delete'}:
        schedule = get_object_or_404(
            TrainingSchedule,
            pk=request.POST.get('schedule_id'),
            organization=organization,
        )
        if action == 'cancel':
            schedule.status = TrainingSchedule.Status.CANCELLED
            schedule.save(update_fields=('status', 'updated_at'))
            dispatch_training_notifications(schedule.pk)
            messages.success(request, 'Training cancelled. Assigned users were notified.')
        else:
            TrainingNotification.objects.filter(schedule=schedule).update(
                title='Training cancelled',
                cancelled_at=timezone.now(),
            )
            schedule.delete()
            messages.success(request, 'Training schedule deleted. Assigned users were notified.')
        return redirect('game:training-schedules')

    instance = None
    if request.method == 'POST' and action == 'edit':
        instance = get_object_or_404(
            TrainingSchedule,
            pk=request.POST.get('schedule_id'),
            organization=organization,
        )
    form = TrainingScheduleForm(
        request.POST if request.method == 'POST' and action in {'create', 'edit'} else None,
        organization=organization,
        instance=instance,
    )
    if request.method == 'POST' and action in {'create', 'edit'} and form.is_valid():
        with transaction.atomic():
            schedule = form.save(user=request.user, instance=instance)
            dispatch_training_notifications(schedule.pk)
        messages.success(request, 'Training schedule saved. Assigned users were notified.')
        return redirect('game:training-schedules')

    schedules = list(
        TrainingSchedule.objects.filter(organization=organization)
        .select_related('lab')
        .prefetch_related('assignments__membership__user')
    )
    edit_forms = {
        schedule.pk: TrainingScheduleForm(organization=organization, instance=schedule)
        for schedule in schedules
    }
    for schedule in schedules:
        schedule.edit_form = edit_forms[schedule.pk]
    return render(request, 'game/training_schedules.html', {
        'organization': organization,
        'form': form,
        'schedules': schedules,
        'edit_forms': edit_forms,
        'active_section': 'participants',
        'page_title': 'Schedule training',
    })


@login_required
def notifications(request):
    items, unread_count = get_notification_feed(request.user)
    requested_side = request.GET.get('side')
    if request.user.is_staff and requested_side in {'admin', 'participant'}:
        notification_side = requested_side
    else:
        notification_side = 'admin' if request.user.is_staff else 'participant'
    active_tab = 'unread' if request.GET.get('tab') == 'unread' else 'all'
    visible_items = [item for item in items if item['unread']] if active_tab == 'unread' else items
    context = {
        'notification_items': visible_items,
        'visible_notification_groups': group_notification_items(visible_items),
        'latest_notifications': items[:5],
        'latest_notification_groups': group_notification_items(items[:5]),
        'notification_unread_count': unread_count,
        'all_notifications_unread_count': unread_count,
        'notification_total_count': len(items),
        'active_notification_tab': active_tab,
        'active_section': 'notifications' if notification_side == 'admin' else None,
        'notification_side': notification_side,
        'page_title': 'Notifications',
    }
    template = (
        'game/notifications.html'
        if notification_side == 'admin'
        else 'learn/notifications.html'
    )
    return render(request, template, context)


@login_required
@require_POST
def open_training_notification(request, notification_id):
    notice = get_object_or_404(
        TrainingNotification.objects.select_related('schedule__lab'),
        pk=notification_id,
        recipient=request.user,
    )
    if notice.read_at is None:
        notice.read_at = timezone.now()
        notice.save(update_fields=('read_at',))
    schedule = notice.schedule
    if schedule is None or schedule.status != TrainingSchedule.Status.SCHEDULED or notice.cancelled_at:
        return redirect('game:notifications')
    if timezone.now() < notice.scheduled_at:
        return render(request, 'game/training_notification_detail.html', {
            'notification': notice,
            'page_title': notice.training_name,
        })
    return redirect('learn:lab-detail', slug=schedule.lab.slug)


@login_required
@require_POST
def open_notification(request, kind, notification_id):
    requested_side = request.POST.get('side')
    notification_side = (
        requested_side
        if request.user.is_staff and requested_side in {'admin', 'participant'}
        else ('admin' if request.user.is_staff else 'participant')
    )
    detail_template = (
        'game/notification_detail.html'
        if notification_side == 'admin'
        else 'learn/notification_detail.html'
    )
    if kind == 'maintenance':
        from maintenance.models import MaintenanceNotification
        notice = get_object_or_404(
            MaintenanceNotification.objects.select_related('window'),
            pk=notification_id,
            recipient=request.user,
        )
        if notice.read_at is None:
            MaintenanceNotification.objects.filter(
                recipient=request.user,
                window_id=notice.window_id,
                read_at__isnull=True,
            ).update(read_at=timezone.now())
        return render(request, detail_template, notification_detail_context(kind, notice))

    if kind == 'training':
        notice = get_object_or_404(
            TrainingNotification.objects.select_related('schedule__lab'),
            pk=notification_id,
            recipient=request.user,
        )
        if notice.read_at is None:
            notice.read_at = timezone.now()
            notice.save(update_fields=('read_at',))
        schedule = notice.schedule
        if schedule and schedule.status == TrainingSchedule.Status.SCHEDULED and not notice.cancelled_at:
            if timezone.now() >= notice.scheduled_at:
                return redirect('learn:lab-detail', slug=schedule.lab.slug)
        return render(request, detail_template, notification_detail_context(kind, notice))

    raise Http404


def _workspace_member_limit_reached(organization):
    seat_limit = organization.plan.seat_limit or 0
    return bool(
        seat_limit
        and OrganizationMembership.objects.filter(
            organization=organization,
            is_active=True,
        ).count() >= seat_limit
    )


def _leaderboard_rows(organization, team, since=None):
    memberships = OrganizationMembership.objects.filter(
        organization=organization,
        role=OrganizationMembership.Role.PARTICIPANT,
        is_active=True,
    )
    if team is not None:
        memberships = memberships.filter(team_assignments__team=team)
    memberships = list(memberships.select_related('user').distinct())
    if not memberships:
        return []
    middle_names = dict(UserProfile.objects.filter(
        user_id__in=[membership.user_id for membership in memberships],
    ).values_list('user_id', 'middle_name'))

    scores = ScenarioAttempt.objects.filter(
        user_id__in=[membership.user_id for membership in memberships],
        training_round__membership__organization=organization,
    )
    if since is not None:
        scores = scores.filter(submitted_at__gte=since)
    points_by_user = dict(
        scores.values('user_id')
        .annotate(
            points=Count(
                'scenario_id',
                filter=Q(answer=F('scenario__kind')),
                distinct=True,
            ),
        )
        .values_list('user_id', 'points')
    )
    from learn.models import LabAttempt
    lab_scores = LabAttempt.objects.filter(
        user_id__in=[membership.user_id for membership in memberships],
        organization=organization, is_scored=True,
    )
    if since is not None:
        lab_scores = lab_scores.filter(completed_at__gte=since)
    for user_id, points in lab_scores.values('user_id').annotate(points=Sum('score')).values_list('user_id', 'points'):
        points_by_user[user_id] = points_by_user.get(user_id, 0) + (points or 0)

    entries = [
        {
            'user_id': membership.user_id,
            'display_name': ' '.join(part for part in (
                membership.user.first_name,
                middle_names.get(membership.user_id, ''),
                membership.user.last_name,
            ) if part.strip()).strip() or membership.user.get_username(),
            'points': points_by_user.get(membership.user_id, 0),
        }
        for membership in memberships
    ]
    entries.sort(key=lambda entry: (-entry['points'], entry['display_name'].casefold()))
    previous_points = None
    rank = 0
    for index, entry in enumerate(entries, start=1):
        if entry['points'] != previous_points:
            rank = index
            previous_points = entry['points']
        entry['rank'] = rank
    return entries


def _dashboard_response(
    request,
    organization,
    stats,
    create_form=None,
    edit_forms=None,
    selected_team=None,
    workspace_form=None,
    participant_form=None,
    existing_participant_form=None,
):
    teams = list(Team.objects.filter(organization=organization).order_by('name', 'pk')) if organization else []
    selected_team_id = request.GET.get('team')
    if selected_team_id:
        selected_team = next(
            (team for team in teams if str(team.pk) == selected_team_id),
            None,
        )
        if selected_team is None and teams:
            selected_team = teams[0]
    elif selected_team is None and teams:
        selected_team = teams[0]

    if selected_team and selected_team not in teams:
        selected_team = None

    rows = []
    weekly_rows = []
    reset_at = None
    if organization and selected_team:
        reset_at = (
            WeeklyLeaderboardReset.objects
            .filter(team=selected_team)
            .order_by('-reset_at')
            .values_list('reset_at', flat=True)
            .first()
        )
        now = timezone.localtime()
        week_start = timezone.make_aware(
            datetime.combine(now.date() - timedelta(days=now.weekday()), time.min),
            timezone.get_current_timezone(),
        )
        weekly_start = max(week_start, reset_at) if reset_at else week_start
        if not selected_team.league_hidden:
            rows = _leaderboard_rows(organization, selected_team)
            weekly_rows = _leaderboard_rows(organization, selected_team, weekly_start)

    leaderboard_page = Paginator(rows, 10).get_page(request.GET.get('all_page'))
    weekly_leaderboard_page = Paginator(weekly_rows, 10).get_page(request.GET.get('weekly_page'))

    edit_forms = edit_forms or {}
    team_rows = [
        {
            'team': team,
            'form': edit_forms.get(
                team.pk,
                TeamEditForm(instance=team, organization=organization),
            ),
            'has_join_code': bool(team.join_code_digest),
        }
        for team in teams
    ]
    reveal = request.session.pop('team_join_code_reveal', None)
    if reveal:
        revealed_team = next(
            (team for team in teams if team.pk == reveal.get('team_id')),
            None,
        )
        if revealed_team:
            reveal = {'team': revealed_team, 'code': reveal.get('code', '')}
        else:
            reveal = None

    existing_participant_form = existing_participant_form or (
        ExistingParticipantForm() if organization else None
    )
    response = render(request, 'game/dashboard.html', {
        'active_section': 'dashboard',
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
        'organization': organization,
        'stats': stats,
        'create_team_form': create_form or (
            TeamForm(organization=organization) if organization else None
        ),
        'workspace_form': workspace_form or (
            WorkspaceForm() if organization is None else None
        ),
        'participant_form': participant_form or (
            DashboardParticipantForm() if organization else None
        ),
        'existing_participant_form': existing_participant_form,
        'available_existing_user_count': (
            existing_participant_form.fields['user'].queryset.count()
            if existing_participant_form else 0
        ),
        'team_rows': team_rows,
        'selected_team': selected_team,
        'leaderboard_rows': leaderboard_page,
        'weekly_leaderboard_rows': weekly_leaderboard_page,
        'leaderboard_page': leaderboard_page,
        'weekly_leaderboard_page': weekly_leaderboard_page,
        'weekly_reset_at': reset_at,
        'join_code_reveal': reveal,
        'dashboard_data': _dashboard_context(request.user)[2],
    })
    response['Cache-Control'] = 'private, no-store'
    return response


def _dashboard_redirect(team=None):
    url = reverse('game:dashboard')
    if team is not None:
        url = f'{url}?team={team.pk}'
    return redirect(url)


@staff_required
@require_POST
def create_team(request):
    organization = _admin_organization(request.user)
    form = TeamForm(request.POST, organization=organization)
    if form.is_valid():
        with transaction.atomic():
            team = form.save(commit=False)
            team.organization = organization
            team.save()
        messages.success(request, 'Team created.')
        return _dashboard_redirect(team)

    dashboard_organization, stats, _ = _dashboard_context(request.user)
    return _dashboard_response(request, dashboard_organization, stats, create_form=form)


@staff_required
@require_POST
def edit_team(request, team_id):
    organization = _admin_organization(request.user)
    team = get_object_or_404(Team, pk=team_id, organization=organization)
    form = TeamEditForm(request.POST, instance=team, organization=organization)
    if form.is_valid():
        form.save()
        messages.success(request, 'Team settings saved.')
        return _dashboard_redirect(team)

    dashboard_organization, stats, _ = _dashboard_context(request.user)
    return _dashboard_response(
        request,
        dashboard_organization,
        stats,
        edit_forms={team.pk: form},
        selected_team=team,
    )


@staff_required
@require_POST
def reset_team_join_code(request, team_id):
    organization = _admin_organization(request.user)
    team = get_object_or_404(Team, pk=team_id, organization=organization)
    code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(16))
    team.join_code_digest = hashlib.sha256(code.encode('ascii')).hexdigest()
    team.save(update_fields=('join_code_digest',))
    request.session['team_join_code_reveal'] = {
        'team_id': team.pk,
        'code': code,
    }
    request.session.modified = True
    return _dashboard_redirect(team)


@staff_required
@require_POST
def reset_weekly_leaderboard(request):
    organization = _admin_organization(request.user)
    team = get_object_or_404(
        Team,
        pk=request.POST.get('team'),
        organization=organization,
    )
    WeeklyLeaderboardReset.objects.create(
        team=team,
        reset_by=request.user,
    )
    messages.success(request, f'This week’s leaderboard for {team.name} has been reset.')
    return _dashboard_redirect(team)


@staff_required
def section(request, slug):
    if slug == 'reports':
        return redirect('reports:index')
    if slug == 'participants':
        organization, _, _ = _dashboard_context(request.user)
        return _participants_page(request, organization)
    if slug == 'library':
        return redirect('admin:learn_learningpath_changelist')
    title, description = SECTION_DETAILS.get(slug, ('Coming soon', 'This Clickwise section is not available yet.'))
    return render(request, 'game/section.html', {
        'active_section': slug,
        'section_title': title,
        'section_description': description,
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
    })


@staff_required
def participants(request):
    organization, _, _ = _dashboard_context(request.user)
    return _participants_page(request, organization)


@staff_required
@require_POST
def update_participant(request, user_id):
    organization_membership = (
        OrganizationMembership.objects
        .filter(
            user=request.user,
            is_active=True,
            role=OrganizationMembership.Role.ADMIN,
        )
        .select_related('organization')
        .order_by('organization__name', 'organization_id')
        .first()
    )
    organization = organization_membership.organization if organization_membership else None
    membership = None
    if organization:
        membership = get_object_or_404(
            OrganizationMembership.objects.select_related('user').filter(
                user__is_staff=False,
                user__is_superuser=False,
            ),
            user_id=user_id,
            organization=organization,
            role=OrganizationMembership.Role.PARTICIPANT,
            is_active=True,
        )
        user = membership.user
    else:
        if not request.user.is_superuser:
            raise PermissionDenied
        user = get_object_or_404(
            User._default_manager,
            pk=user_id,
            is_staff=False,
            is_superuser=False,
        )
    form = ParticipantDetailsForm(
        request.POST,
        user=user,
        membership=membership,
        organization=organization,
    )
    if form.is_valid():
        with transaction.atomic():
            form.save()
        messages.success(request, 'Participant details and groups were updated.')
        return redirect('game:participants')
    return _participants_page(
        request,
        organization,
        edit_forms={(membership.pk if membership else user.pk): form},
    )


@staff_required
@require_POST
def delete_participant(request, user_id):
    organization_membership = (
        OrganizationMembership.objects
        .filter(
            user=request.user,
            is_active=True,
            role=OrganizationMembership.Role.ADMIN,
        )
        .select_related('organization')
        .order_by('organization__name', 'organization_id')
        .first()
    )
    organization = organization_membership.organization if organization_membership else None

    if organization:
        membership = get_object_or_404(
            OrganizationMembership.objects.select_related('user').filter(
                user__is_staff=False,
                user__is_superuser=False,
            ),
            user_id=user_id,
            organization=organization,
            role=OrganizationMembership.Role.PARTICIPANT,
            is_active=True,
        )
        user = membership.user
        other_workspace_memberships = (
            OrganizationMembership.objects
            .filter(user=user)
            .exclude(organization=organization)
            .exists()
        )
        if other_workspace_memberships and not request.user.is_superuser:
            messages.error(
                request,
                'This account belongs to another workspace and cannot be deleted here.',
            )
            return redirect('game:participants')
    else:
        if not request.user.is_superuser:
            raise PermissionDenied
        user = get_object_or_404(
            User._default_manager,
            pk=user_id,
            is_staff=False,
            is_superuser=False,
        )

    username = user.get_username()
    with transaction.atomic():
        user.delete()
    messages.success(request, f'User {username} and their account data were deleted.')
    return redirect('game:participants')


def _participants_page(request, organization, edit_forms=None):
    teams = list(Team.objects.filter(organization=organization).order_by('name', 'pk')) if organization else []
    memberships = []
    points_by_membership = {}
    lab_points_by_user = {}
    if organization:
        memberships = list(
            OrganizationMembership.objects.filter(
                organization=organization,
                role=OrganizationMembership.Role.PARTICIPANT,
                is_active=True,
                user__is_staff=False,
                user__is_superuser=False,
            )
            .select_related('user', 'user__profile')
            .prefetch_related('team_assignments__team')
            .order_by('user__last_name', 'user__first_name', 'user__username')
        )
        membership_ids = [membership.pk for membership in memberships]
        if membership_ids:
            points_by_membership = dict(
                ScenarioAttempt.objects.filter(
                    training_round__membership_id__in=membership_ids,
                )
                .values('training_round__membership_id')
                .annotate(points=Count('pk', filter=Q(answer=F('scenario__kind'))))
                .values_list('training_round__membership_id', 'points')
            )
            from learn.models import LabAttempt

            lab_points_by_user = dict(
                LabAttempt.objects.filter(
                    user_id__in=[membership.user_id for membership in memberships],
                    organization=organization,
                    is_scored=True,
                )
                .values('user_id')
                .annotate(points=Sum('score'))
                .values_list('user_id', 'points')
            )

    rows = []
    edit_forms = edit_forms or {}
    if organization:
        for membership in memberships:
            row_form = edit_forms.get(membership.pk) or ParticipantDetailsForm(
                user=membership.user,
                membership=membership,
                organization=organization,
            )
            rows.append({
                'key': membership.pk,
                'user': membership.user,
                'form': row_form,
                'league_names': [
                    assignment.team.name
                    for assignment in membership.team_assignments.all()
                ],
                'points': (
                    points_by_membership.get(membership.pk, 0)
                    + lab_points_by_user.get(membership.user_id, 0)
                ),
            })
    elif request.user.is_superuser:
        users = User._default_manager.filter(
            is_staff=False,
            is_superuser=False,
        ).select_related('profile').order_by(
            'last_name', 'first_name', 'username',
        )
        for user in users:
            row_form = edit_forms.get(user.pk) or ParticipantDetailsForm(user=user)
            rows.append({
                'key': user.pk,
                'user': user,
                'form': row_form,
                'league_names': [],
                'points': 0,
            })

    response = render(request, 'game/participants.html', {
        'active_section': 'participants',
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
        'organization': organization,
        'can_view_unassigned_users': request.user.is_superuser,
        'participant_rows': rows,
        'participant_count': len(rows),
        'participant_count_label': 'participant' if organization else 'user',
        'teams': teams,
        'participant_leaderboard': (
            _leaderboard_rows(organization, None)[:10] if organization else []
        ),
    })
    response['Cache-Control'] = 'private, no-store'
    return response
