from datetime import datetime, time, timedelta
from functools import wraps
import hashlib
import secrets
import string

from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Avg, Count, F, Q
from django.db.models.functions import Coalesce, TruncDate
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import TeamEditForm, TeamForm
from .models import (
    AttemptRedFlag,
    OrganizationMembership,
    Scenario,
    ScenarioAttempt,
    Team,
    TrainingRound,
    WeeklyLeaderboardReset,
)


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
        'participants': 0,
        'participants_added': 0,
        'scenarios': 0,
        'phishing_scenarios': 0,
        'legitimate_scenarios': 0,
        'rounds': 0,
        'correct': 0,
        'missed': 0,
        'plan_name': organization.plan.name if organization else '',
        'seats_used': 0,
        'seat_limit': organization.plan.seat_limit or 0 if organization else 0,
    }
    data = {
        'scenarios': [],
        'recent_activity': [],
        'participation': {'weekly': [], 'monthly': []},
        'missed_flags': {'this-month': [], 'last-month': []},
    }
    if organization is None:
        return organization, stats, data

    today = timezone.localdate()
    month_start = today.replace(day=1)
    previous_month_end = month_start - timedelta(days=1)
    previous_month_start = previous_month_end.replace(day=1)
    memberships = OrganizationMembership.objects.filter(
        organization=organization,
        is_active=True,
    )
    participants = memberships.filter(role=OrganizationMembership.Role.PARTICIPANT)
    stats.update({
        'participants': participants.count(),
        'participants_added': participants.filter(joined_at__gte=_day_start(month_start)).count(),
        'seats_used': memberships.count(),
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
        .order_by('-started_at', '-pk')[:4]
    )
    data['recent_activity'] = [
        {
            'name': training_round.membership.user.get_full_name().strip()
            or training_round.membership.user.get_username(),
            'team': next(
                (
                    assignment.team.name
                    for assignment in training_round.membership.team_assignments.all()
                ),
                'Unassigned',
            ),
            'round': f'Round {training_round.round_number}',
            'score': f'{training_round.correct_count}/{training_round.attempt_count}',
        }
        for training_round in recent_rounds
    ]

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

    scores = ScenarioAttempt.objects.filter(
        training_round__membership_id__in=[membership.pk for membership in memberships],
        training_round__membership__organization=organization,
    )
    if since is not None:
        scores = scores.filter(submitted_at__gte=since)
    points_by_membership = dict(
        scores.values('training_round__membership_id')
        .annotate(points=Count('pk', filter=Q(answer=F('scenario__kind'))))
        .values_list('training_round__membership_id', 'points')
    )

    entries = [
        {
            'display_name': membership.user.get_full_name().strip()
            or membership.user.get_username(),
            'points': points_by_membership[membership.pk],
        }
        for membership in memberships
        if membership.pk in points_by_membership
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

    response = render(request, 'game/dashboard.html', {
        'active_section': 'dashboard',
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
        'organization': organization,
        'stats': stats,
        'create_team_form': create_form or (
            TeamForm(organization=organization) if organization else None
        ),
        'team_rows': team_rows,
        'selected_team': selected_team,
        'leaderboard_rows': rows,
        'weekly_leaderboard_rows': weekly_rows,
        'weekly_reset_at': reset_at,
        'join_code_reveal': reveal,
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
    title, description = SECTION_DETAILS.get(slug, ('Coming soon', 'This Clickwise section is not available yet.'))
    return render(request, 'game/section.html', {
        'active_section': slug,
        'section_title': title,
        'section_description': description,
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
    })
