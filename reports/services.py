import hashlib
import json
from datetime import datetime, time, timedelta

from django.core.cache import cache
from django.db.models import Count, Exists, F, Max, OuterRef, Q, Sum
from django.db.models.functions import TruncDay, TruncWeek
from django.utils import timezone

from game.models import OrganizationMembership, TeamMembership
from learn.models import EmailLab, LabAttempt, LabFlagOutcome


KPI_CACHE_TIMEOUT = 300


def _cache_version_key(organization_id):
    return f'reports:data-version:{organization_id}'


def invalidate_reports_cache(organization_id):
    if organization_id is None:
        return
    key = _cache_version_key(organization_id)
    cache.add(key, 0, timeout=None)
    cache.incr(key)


def _date_bounds(date_from, date_to):
    current_timezone = timezone.get_current_timezone()
    start_at = timezone.make_aware(
        datetime.combine(date_from, time.min),
        current_timezone,
    )
    end_at = timezone.make_aware(
        datetime.combine(date_to + timedelta(days=1), time.min),
        current_timezone,
    )
    return start_at, end_at


def _apply_attempt_filters(attempts, organization_ids, difficulty, team_id):
    attempts = attempts.filter(organization_id__in=organization_ids)
    if difficulty in EmailLab.Difficulty.values:
        attempts = attempts.filter(lab__difficulty=difficulty)
    elif difficulty not in {'all', 'random'}:
        raise ValueError('Unsupported report difficulty.')
    if team_id is not None:
        team_memberships = TeamMembership.objects.filter(
            membership__user_id=OuterRef('user_id'),
            membership__organization_id__in=organization_ids,
            team_id=team_id,
        )
        attempts = attempts.filter(Exists(team_memberships))
    return attempts


def _completed_attempts(organization_ids, difficulty, team_id):
    attempts = LabAttempt.objects.filter(status=LabAttempt.Status.COMPLETED)
    return _apply_attempt_filters(attempts, organization_ids, difficulty, team_id)


def _attempts_for_period(organization_ids, date_from, date_to, difficulty, team_id):
    start_at, end_at = _date_bounds(date_from, date_to)
    return _completed_attempts(
        organization_ids,
        difficulty,
        team_id,
    ).filter(
        completed_at__gte=start_at,
        completed_at__lt=end_at,
    )


def _in_progress_in_scope(organization_ids, difficulty, team_id):
    attempts = LabAttempt.objects.filter(
        status=LabAttempt.Status.IN_PROGRESS,
    ).filter(
        Q(lab__organization__isnull=True)
        | Q(lab__organization_id__in=organization_ids),
    )
    active_memberships = OrganizationMembership.objects.filter(
        user_id=OuterRef('user_id'),
        organization_id__in=organization_ids,
        role=OrganizationMembership.Role.PARTICIPANT,
        is_active=True,
    )
    attempts = attempts.filter(Exists(active_memberships))
    if difficulty in EmailLab.Difficulty.values:
        attempts = attempts.filter(lab__difficulty=difficulty)
    elif difficulty not in {'all', 'random'}:
        raise ValueError('Unsupported report difficulty.')
    if team_id is not None:
        team_memberships = TeamMembership.objects.filter(
            membership__user_id=OuterRef('user_id'),
            membership__organization_id__in=organization_ids,
            team_id=team_id,
        )
        attempts = attempts.filter(Exists(team_memberships))
    return attempts


def _in_progress_attempts(organization_ids, date_from, date_to, difficulty, team_id):
    start_at, end_at = _date_bounds(date_from, date_to)
    return _in_progress_in_scope(
        organization_ids,
        difficulty,
        team_id,
    ).filter(
        started_at__gte=start_at,
        started_at__lt=end_at,
    )


def _aggregate_attempts(attempts):
    return attempts.aggregate(
        attempts=Count('pk'),
        active_users=Count('user_id', distinct=True),
        correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
        phishing_attempts=Count('pk', filter=Q(lab__is_phishing=True)),
        phishing_correct=Count(
            'pk',
            filter=Q(lab__is_phishing=True, verdict='phishing'),
        ),
    )


def _percentage(numerator, denominator):
    return round(numerator * 100 / denominator, 1) if denominator else None


def _sparkline_points(values):
    values = [value for value in values if value is not None]
    if not values:
        values = [0]
    if len(values) > 8:
        values = [
            values[round(index * (len(values) - 1) / 7)]
            for index in range(8)
        ]
    minimum = min(values)
    maximum = max(values)
    spread = maximum - minimum
    points = []
    for index, value in enumerate(values):
        x = round(index * 116 / max(1, len(values) - 1) + 2)
        y = round(28 - ((value - minimum) / spread * 24)) if spread else 16
        points.append(f'{x},{y}')
    return ' '.join(points)


def _change(current, previous):
    if current is None:
        return 'No comparison yet', 'flat'
    if previous is None:
        return ('New' if current else 'No prior activity'), 'up' if current else 'flat'
    if previous == 0:
        if current == 0:
            return '0.0%', 'flat'
        return 'New', 'up'
    change = round((current - previous) * 100 / abs(previous), 1)
    direction = 'up' if change > 0 else 'down' if change < 0 else 'flat'
    if direction == 'flat':
        return '0.0%', direction
    return f'{abs(change):.1f}%', direction


def _daily_metrics(attempts):
    current_timezone = timezone.get_current_timezone()
    return list(
        attempts
        .annotate(day=TruncDay('completed_at', tzinfo=current_timezone))
        .values('day')
        .annotate(
            attempts=Count('pk'),
            active_users=Count('user_id', distinct=True),
            correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
            phishing_attempts=Count('pk', filter=Q(lab__is_phishing=True)),
            phishing_correct=Count(
                'pk',
                filter=Q(lab__is_phishing=True, verdict='phishing'),
            ),
        )
        .order_by('day')
    )


def _build_kpis(organization_ids, date_from, date_to, difficulty, team_id):
    current_attempts = _attempts_for_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    period_days = (date_to - date_from).days + 1
    previous_to = date_from - timedelta(days=1)
    previous_from = previous_to - timedelta(days=period_days - 1)
    previous_attempts = _attempts_for_period(
        organization_ids, previous_from, previous_to, difficulty, team_id,
    )
    current = _aggregate_attempts(current_attempts)
    previous = _aggregate_attempts(previous_attempts)

    daily = _daily_metrics(current_attempts)
    sparkline_series = {
        'active_users': [row['active_users'] for row in daily],
        'labs_completed': [row['attempts'] for row in daily],
        'accuracy': [
            _percentage(row['correct'], row['attempts'])
            for row in daily
        ],
        'phish_report_rate': [
            _percentage(row['phishing_correct'], row['phishing_attempts'])
            for row in daily
        ],
    }

    current_values = {
        'active_users': current['active_users'],
        'labs_completed': current['attempts'],
        'accuracy': _percentage(current['correct'], current['attempts']),
        'phish_report_rate': _percentage(
            current['phishing_correct'],
            current['phishing_attempts'],
        ),
    }
    previous_values = {
        'active_users': previous['active_users'],
        'labs_completed': previous['attempts'],
        'accuracy': _percentage(previous['correct'], previous['attempts']),
        'phish_report_rate': _percentage(
            previous['phishing_correct'],
            previous['phishing_attempts'],
        ),
    }
    labels = {
        'active_users': ('Total active users', '', 'Distinct users with a completed lab'),
        'labs_completed': ('Labs completed', '', 'Completed lab attempts'),
        'accuracy': ('Average accuracy', '%', 'Correct verdicts divided by completed attempts'),
        'phish_report_rate': (
            'Phish-report rate',
            '%',
            'Correct phishing verdicts divided by attempts on phishing labs',
        ),
    }
    metrics = []
    for key, (label, unit, description) in labels.items():
        value = current_values[key]
        change, direction = _change(value, previous_values[key])
        metrics.append({
            'key': key,
            'label': label,
            'description': description,
            'display_value': (
                '—' if value is None
                else f'{value:.1f}' if unit
                else str(value)
            ),
            'unit': unit if value is not None else '',
            'change': change,
            'direction': direction,
            'sparkline_points': _sparkline_points(sparkline_series[key]),
            'sparkline_label': f'Illustrative trend for {label.lower()}',
        })
    return {
        'metrics': metrics,
        'has_attempts': current['attempts'] > 0,
    }


def _normalize_organization_ids(organization_ids):
    return tuple(sorted({int(organization_id) for organization_id in organization_ids}))


def _cached_report_data(
    name,
    organization_ids,
    date_from,
    date_to,
    difficulty,
    team_id,
    builder,
    extra=None,
):
    versions = tuple(
        (organization_id, cache.get(_cache_version_key(organization_id), 0))
        for organization_id in organization_ids
    )
    key_data = {
        'organizations': organization_ids,
        'version': versions,
        'date_from': date_from.isoformat(),
        'date_to': date_to.isoformat(),
        'difficulty': difficulty,
        'team': team_id,
        'extra': extra or {},
    }
    cache_key = f'reports:{name}:v1:' + hashlib.sha256(
        json.dumps(key_data, sort_keys=True).encode(),
    ).hexdigest()
    return cache.get_or_set(cache_key, builder, timeout=KPI_CACHE_TIMEOUT)


def get_kpi_metrics(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)
    return _cached_report_data(
        'kpi',
        organization_ids,
        date_from,
        date_to,
        difficulty,
        team_id,
        lambda: _build_kpis(
            organization_ids,
            date_from,
            date_to,
            difficulty,
            team_id,
        ),
    )


def _period_label(value):
    return (value.date() if isinstance(value, datetime) else value).isoformat()


def _period_labels(date_from, date_to, granularity):
    cursor = date_from
    if granularity == 'weekly':
        cursor -= timedelta(days=cursor.weekday())
    step = timedelta(days=7 if granularity == 'weekly' else 1)
    labels = []
    while cursor <= date_to:
        labels.append(cursor.isoformat())
        cursor += step
    return labels


def _chart_payload(labels, datasets, has_data, summary):
    return {
        'labels': labels,
        'datasets': datasets,
        'has_data': has_data,
        'summary': summary if has_data else 'No attempts in this period yet.',
    }


def get_accuracy_trend(
    organization_ids,
    date_from,
    date_to,
    difficulty='all',
    team_id=None,
    granularity='daily',
):
    if granularity not in {'daily', 'weekly'}:
        raise ValueError('Unsupported chart granularity.')
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        truncation = TruncDay if granularity == 'daily' else TruncWeek
        rows = list(
            _attempts_for_period(
                organization_ids, date_from, date_to, difficulty, team_id,
            )
            .annotate(period=truncation(
                'completed_at',
                tzinfo=timezone.get_current_timezone(),
            ))
            .values('period', 'lab__difficulty')
            .annotate(
                total=Count('pk'),
                correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
            )
            .order_by('period')
        )
        periods = _period_labels(date_from, date_to, granularity)
        values = {
            (_period_label(row['period']), row['lab__difficulty']): _percentage(
                row['correct'],
                row['total'],
            )
            for row in rows
        }
        totals = {
            difficulty: {
                'correct': sum(
                    row['correct'] for row in rows
                    if row['lab__difficulty'] == difficulty
                ),
                'total': sum(
                    row['total'] for row in rows
                    if row['lab__difficulty'] == difficulty
                ),
            }
            for difficulty, _ in EmailLab.Difficulty.choices
        }
        datasets = [
            {
                'label': label,
                'data': [values.get((period, difficulty)) for period in periods],
            }
            for difficulty, label in EmailLab.Difficulty.choices
        ]
        summary_parts = [
            f'{label} {_percentage(totals[difficulty]["correct"], totals[difficulty]["total"]):g}%'
            for difficulty, label in EmailLab.Difficulty.choices
            if totals[difficulty]['total']
        ]
        return _chart_payload(
            periods,
            datasets,
            bool(rows),
            f'Accuracy by difficulty: {", ".join(summary_parts)}.',
        )

    return _cached_report_data(
        'accuracy-trend',
        organization_ids,
        date_from,
        date_to,
        difficulty,
        team_id,
        build,
        extra={'granularity': granularity},
    )


def get_attempts_by_lab(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        rows = list(
            _attempts_for_period(
                organization_ids, date_from, date_to, difficulty, team_id,
            )
            .values('lab_id', 'lab__title')
            .annotate(
                total=Count('pk'),
                correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
                incorrect=Count(
                    'pk',
                    filter=~Q(verdict=F('lab__correct_verdict')),
                ),
            )
            .order_by('-total', 'lab__title')[:10]
        )
        labels = [row['lab__title'] for row in rows]
        datasets = [
            {'label': 'Correct', 'data': [row['correct'] for row in rows]},
            {'label': 'Incorrect', 'data': [row['incorrect'] for row in rows]},
        ]
        summary = 'Most attempted labs: ' + ', '.join(
            f'{row["lab__title"]} ({row["total"]} attempts)'
            for row in rows
        ) + '.'
        return _chart_payload(labels, datasets, bool(rows), summary)

    return _cached_report_data(
        'attempts-by-lab', organization_ids, date_from, date_to,
        difficulty, team_id, build,
    )


def get_missed_flags(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        attempts = _attempts_for_period(
            organization_ids, date_from, date_to, difficulty, team_id,
        )
        rows = list(
            LabFlagOutcome.objects
            .filter(attempt__in=attempts, found=False)
            .values('red_flag__label')
            .annotate(misses=Count('pk'))
            .order_by('-misses', 'red_flag__label')[:10]
        )
        labels = [row['red_flag__label'] for row in rows]
        datasets = [{'label': 'Missed flags', 'data': [row['misses'] for row in rows]}]
        summary = 'Most missed red flags: ' + ', '.join(
            f'{row["red_flag__label"]} ({row["misses"]} misses)'
            for row in rows
        ) + '.'
        return _chart_payload(labels, datasets, bool(rows), summary)

    return _cached_report_data(
        'missed-flags', organization_ids, date_from, date_to,
        difficulty, team_id, build,
    )


def get_outcomes(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        attempts = _attempts_for_period(
            organization_ids, date_from, date_to, difficulty, team_id,
        )
        totals = _aggregate_attempts(attempts)
        skipped = _in_progress_attempts(
            organization_ids, date_from, date_to, difficulty, team_id,
        ).count()
        incorrect = totals['attempts'] - totals['correct']
        values = [totals['correct'], incorrect, skipped]
        return _chart_payload(
            ['Correct', 'Incorrect', 'Skipped'],
            [{'label': 'Outcomes', 'data': values}],
            any(values),
            f'Outcomes: {values[0]} correct, {values[1]} incorrect, {values[2]} skipped.',
        )

    return _cached_report_data(
        'outcomes', organization_ids, date_from, date_to,
        difficulty, team_id, build,
    )


def get_accuracy_by_difficulty(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        rows = list(
            _attempts_for_period(
                organization_ids, date_from, date_to, difficulty, team_id,
            )
            .values('lab__difficulty')
            .annotate(
                total=Count('pk'),
                correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
            )
        )
        counts = {
            row['lab__difficulty']: _percentage(row['correct'], row['total'])
            for row in rows
        }
        labels = [label for _, label in EmailLab.Difficulty.choices]
        values = [counts.get(key) for key, _ in EmailLab.Difficulty.choices]
        summary = 'Accuracy by difficulty: ' + ', '.join(
            f'{label} {counts[key]:g}%'
            for key, label in EmailLab.Difficulty.choices
            if counts.get(key) is not None
        ) + '.'
        return _chart_payload(labels, [{'label': 'Accuracy', 'data': values}], bool(rows), summary)

    return _cached_report_data(
        'accuracy-by-difficulty', organization_ids, date_from, date_to,
        difficulty, team_id, build,
    )


def get_points_active(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        rows = list(
            _attempts_for_period(
                organization_ids, date_from, date_to, difficulty, team_id,
            )
            .annotate(week=TruncWeek(
                'completed_at',
                tzinfo=timezone.get_current_timezone(),
            ))
            .values('week')
            .annotate(
                points=Sum('score', filter=Q(is_scored=True)),
                active_users=Count('user_id', distinct=True),
            )
            .order_by('week')
        )
        labels = [_period_label(row['week']) for row in rows]
        points = [row['points'] or 0 for row in rows]
        users = [row['active_users'] for row in rows]
        return _chart_payload(
            labels,
            [
                {'label': 'Points earned', 'data': points},
                {'label': 'Active users', 'data': users},
            ],
            bool(rows),
            f'Weekly totals: {sum(points)} points earned across {max(users, default=0)} active users at peak.',
        )

    return _cached_report_data(
        'points-active', organization_ids, date_from, date_to,
        difficulty, team_id, build,
    )


def _display_name(user):
    profile = getattr(user, 'profile', None)
    parts = (
        user.first_name,
        profile.middle_name if profile else '',
        user.last_name,
    )
    return ' '.join(part.strip() for part in parts if part and part.strip()) or user.get_username()


def get_report_tables(
    organization_ids,
    date_from,
    date_to,
    difficulty='all',
    team_id=None,
):
    organization_ids = _normalize_organization_ids(organization_ids)
    memberships = OrganizationMembership.objects.filter(
        organization_id__in=organization_ids,
        role=OrganizationMembership.Role.PARTICIPANT,
        is_active=True,
    )
    if team_id is not None:
        memberships = memberships.filter(team_assignments__team_id=team_id)
    members = list(
        memberships.select_related('user')
        .prefetch_related('user__profile')
        .distinct()
    )
    user_ids = [membership.user_id for membership in members]
    if not user_ids:
        return {'leaderboard': [], 'at_risk': []}

    period_stats = {
        row['user_id']: row
        for row in _attempts_for_period(
            organization_ids, date_from, date_to, difficulty, team_id,
        )
        .filter(user_id__in=user_ids)
        .values('user_id')
        .annotate(
            attempts=Count('pk'),
            correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
            points=Sum('score', filter=Q(is_scored=True)),
        )
    }

    all_attempts = _completed_attempts(
        organization_ids, difficulty, team_id,
    ).filter(user_id__in=user_ids, completed_at__isnull=False)
    last_active_by_user = dict(
        all_attempts.values('user_id')
        .annotate(last_active=Max('completed_at'))
        .values_list('user_id', 'last_active')
    )
    in_progress_activity = (
        _in_progress_in_scope(organization_ids, difficulty, team_id)
        .filter(user_id__in=user_ids)
        .values('user_id')
        .annotate(last_active=Max('started_at'))
        .values_list('user_id', 'last_active')
    )
    for user_id, started_at in in_progress_activity:
        if started_at and (
            user_id not in last_active_by_user
            or started_at > last_active_by_user[user_id]
        ):
            last_active_by_user[user_id] = started_at
    active_days_by_user = {}
    for row in (
        all_attempts
        .annotate(day=TruncDay('completed_at', tzinfo=timezone.get_current_timezone()))
        .values('user_id', 'day')
        .distinct()
    ):
        active_days_by_user.setdefault(row['user_id'], set()).add(row['day'].date())

    today = timezone.localdate()
    inactive_before = timezone.now() - timedelta(days=14)
    leaderboard = []
    at_risk = []
    for membership in members:
        stats = period_stats.get(membership.user_id, {})
        attempts = stats.get('attempts', 0)
        accuracy = _percentage(stats.get('correct', 0), attempts)
        active_days = active_days_by_user.get(membership.user_id, set())
        streak = 0
        cursor = today
        while cursor in active_days:
            streak += 1
            cursor -= timedelta(days=1)
        last_active = last_active_by_user.get(membership.user_id)
        entry = {
            'user_id': membership.user_id,
            'name': _display_name(membership.user),
            'points': stats.get('points') or 0,
            'accuracy': accuracy,
            'streak': streak,
            'last_active': last_active,
        }
        leaderboard.append(entry)
        low_accuracy = attempts > 0 and stats.get('correct', 0) * 2 < attempts
        inactive = last_active is None or last_active <= inactive_before
        if low_accuracy or inactive:
            reasons = []
            if low_accuracy:
                reasons.append('Accuracy below 50%')
            if inactive:
                reasons.append('Inactive for 14+ days')
            at_risk.append({**entry, 'risk_reasons': reasons})

    leaderboard.sort(key=lambda row: (-row['points'], row['name'].casefold()))
    previous_points = None
    rank = 0
    for index, row in enumerate(leaderboard, start=1):
        if row['points'] != previous_points:
            rank = index
            previous_points = row['points']
        row['rank'] = rank
    at_risk.sort(
        key=lambda row: (
            row['last_active'] is not None,
            row['last_active'] or timezone.now(),
            row['accuracy'] if row['accuracy'] is not None else -1,
        ),
    )
    return {'leaderboard': leaderboard, 'at_risk': at_risk}
