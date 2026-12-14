import hashlib
import json
from datetime import datetime, time, timedelta

from django.core.cache import cache
from django.db.models import Count, Exists, F, Max, OuterRef, Q, Sum
from django.db.models.functions import TruncDay, TruncWeek
from django.utils import timezone

from game.models import (
    OrganizationMembership,
    ScenarioAttempt,
    TeamMembership,
    TrainingRound,
)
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


def _practice_answers_in_scope(organization_ids, difficulty, team_id):
    if difficulty not in {'all', 'random'}:
        return ScenarioAttempt.objects.none()
    attempts = ScenarioAttempt.objects.filter(
        is_legacy_duplicate=False,
        training_round__membership__organization_id__in=organization_ids,
        training_round__membership__role=OrganizationMembership.Role.PARTICIPANT,
        training_round__membership__is_active=True,
    )
    if team_id is not None:
        attempts = attempts.filter(
            training_round__membership__team_assignments__team_id=team_id,
        )
    return attempts


def _practice_answers_for_period(
    organization_ids,
    date_from,
    date_to,
    difficulty,
    team_id,
):
    start_at, end_at = _date_bounds(date_from, date_to)
    return _practice_answers_in_scope(
        organization_ids,
        difficulty,
        team_id,
    ).filter(submitted_at__gte=start_at, submitted_at__lt=end_at)


def _practice_rounds_in_scope(organization_ids, difficulty, team_id):
    if difficulty not in {'all', 'random'}:
        return TrainingRound.objects.none()
    rounds = TrainingRound.objects.filter(
        membership__organization_id__in=organization_ids,
        membership__role=OrganizationMembership.Role.PARTICIPANT,
        membership__is_active=True,
    )
    if team_id is not None:
        rounds = rounds.filter(membership__team_assignments__team_id=team_id)
    return rounds


def _practice_rounds_started_in_period(
    organization_ids,
    date_from,
    date_to,
    difficulty,
    team_id,
):
    start_at, end_at = _date_bounds(date_from, date_to)
    return _practice_rounds_in_scope(
        organization_ids,
        difficulty,
        team_id,
    ).filter(started_at__gte=start_at, started_at__lt=end_at)


def _aggregate_attempts(attempts):
    return attempts.aggregate(
        attempts=Count('pk'),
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


def _change(current, previous, unit):
    if current is None:
        return 'No data', 'flat'
    if previous is None:
        return 'No previous data', 'flat'
    delta = round(current - previous, 1)
    direction = 'up' if delta > 0 else 'down' if delta < 0 else 'flat'
    sign = '+' if delta > 0 else ''
    value = f'{sign}{delta:g}'
    return f'{value} {unit}', direction


def _daily_metrics(attempts):
    current_timezone = timezone.get_current_timezone()
    return list(
        attempts
        .annotate(day=TruncDay('completed_at', tzinfo=current_timezone))
        .values('day')
        .annotate(
            attempts=Count('pk'),
            correct=Count('pk', filter=Q(verdict=F('lab__correct_verdict'))),
            phishing_attempts=Count('pk', filter=Q(lab__is_phishing=True)),
            phishing_correct=Count(
                'pk',
                filter=Q(lab__is_phishing=True, verdict='phishing'),
            ),
        )
        .order_by('day')
    )


def _daily_active_users(
    completed_attempts,
    in_progress_attempts,
    practice_answers,
    practice_rounds,
):
    users_by_day = {}
    activity_sets = (
        (
            completed_attempts.annotate(
                day=TruncDay('completed_at', tzinfo=timezone.get_current_timezone()),
            ).values_list('day', 'user_id').distinct()
        ),
        (
            in_progress_attempts.annotate(
                day=TruncDay('started_at', tzinfo=timezone.get_current_timezone()),
            ).values_list('day', 'user_id').distinct()
        ),
        (
            practice_answers.annotate(
                day=TruncDay('submitted_at', tzinfo=timezone.get_current_timezone()),
            ).values_list('day', 'user_id').distinct()
        ),
        (
            practice_rounds.annotate(
                day=TruncDay('started_at', tzinfo=timezone.get_current_timezone()),
            ).values_list('day', 'membership__user_id').distinct()
        ),
    )
    for activity_set in activity_sets:
        for day, user_id in activity_set:
            users_by_day.setdefault(day.date(), set()).add(user_id)
    return {day: len(user_ids) for day, user_ids in users_by_day.items()}


def _active_user_ids(
    completed_attempts,
    in_progress_attempts,
    practice_answers,
    practice_rounds,
):
    completed_users = set(
        completed_attempts.values_list('user_id', flat=True).distinct(),
    )
    in_progress_users = set(
        in_progress_attempts.values_list('user_id', flat=True).distinct(),
    )
    practice_users = set(
        practice_answers.values_list('user_id', flat=True).distinct(),
    )
    round_users = set(
        practice_rounds.values_list('membership__user_id', flat=True).distinct(),
    )
    return completed_users | in_progress_users | practice_users | round_users


def _aggregate_practice_answers(attempts):
    return attempts.aggregate(
        attempts=Count('pk'),
        correct=Count('pk', filter=Q(answer=F('scenario__kind'))),
        phishing_attempts=Count('pk', filter=Q(scenario__kind='phishing')),
        phishing_correct=Count(
            'pk',
            filter=Q(scenario__kind='phishing', answer='phishing'),
        ),
    )


def _build_kpis(organization_ids, date_from, date_to, difficulty, team_id):
    current_attempts = _attempts_for_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    current_in_progress = _in_progress_attempts(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    current_practice_answers = _practice_answers_for_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    current_practice_rounds = _practice_rounds_started_in_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    period_days = (date_to - date_from).days + 1
    previous_to = date_from - timedelta(days=1)
    previous_from = previous_to - timedelta(days=period_days - 1)
    previous_attempts = _attempts_for_period(
        organization_ids, previous_from, previous_to, difficulty, team_id,
    )
    previous_in_progress = _in_progress_attempts(
        organization_ids, previous_from, previous_to, difficulty, team_id,
    )
    previous_practice_answers = _practice_answers_for_period(
        organization_ids, previous_from, previous_to, difficulty, team_id,
    )
    previous_practice_rounds = _practice_rounds_started_in_period(
        organization_ids, previous_from, previous_to, difficulty, team_id,
    )
    current = _aggregate_attempts(current_attempts)
    previous = _aggregate_attempts(previous_attempts)
    current_practice = _aggregate_practice_answers(current_practice_answers)
    previous_practice = _aggregate_practice_answers(previous_practice_answers)

    daily = _daily_metrics(current_attempts)
    active_users_by_day = _daily_active_users(
        current_attempts,
        current_in_progress,
        current_practice_answers,
        current_practice_rounds,
    )
    daily_by_date = {
        row['day'].date(): {
            'attempts': row['attempts'],
            'correct': row['correct'],
            'phishing_attempts': row['phishing_attempts'],
            'phishing_correct': row['phishing_correct'],
        }
        for row in daily
    }
    practice_daily = (
        current_practice_answers.annotate(
            day=TruncDay('submitted_at', tzinfo=timezone.get_current_timezone()),
        )
        .values('day')
        .annotate(
            attempts=Count('pk'),
            correct=Count('pk', filter=Q(answer=F('scenario__kind'))),
            phishing_attempts=Count('pk', filter=Q(scenario__kind='phishing')),
            phishing_correct=Count(
                'pk',
                filter=Q(scenario__kind='phishing', answer='phishing'),
            ),
        )
    )
    for row in practice_daily:
        day = row['day'].date()
        counts = daily_by_date.setdefault(day, {
            'attempts': 0,
            'correct': 0,
            'phishing_attempts': 0,
            'phishing_correct': 0,
        })
        for key in counts:
            counts[key] += row[key]
    ordered_daily = [daily_by_date[day] for day in sorted(daily_by_date)]
    sparkline_series = {
        'active_users': [
            active_users_by_day[day]
            for day in sorted(active_users_by_day)
        ],
        'labs_completed': [row['attempts'] for row in daily],
        'accuracy': [
            _percentage(row['correct'], row['attempts'])
            for row in ordered_daily
        ],
        'phish_report_rate': [
            _percentage(row['phishing_correct'], row['phishing_attempts'])
            for row in ordered_daily
        ],
    }

    current_values = {
        'active_users': len(_active_user_ids(
            current_attempts,
            current_in_progress,
            current_practice_answers,
            current_practice_rounds,
        )),
        'labs_completed': current['attempts'],
        'accuracy': _percentage(
            current['correct'] + current_practice['correct'],
            current['attempts'] + current_practice['attempts'],
        ),
        'phish_report_rate': _percentage(
            current['phishing_correct'] + current_practice['phishing_correct'],
            current['phishing_attempts'] + current_practice['phishing_attempts'],
        ),
    }
    previous_values = {
        'active_users': len(_active_user_ids(
            previous_attempts,
            previous_in_progress,
            previous_practice_answers,
            previous_practice_rounds,
        )),
        'labs_completed': previous['attempts'],
        'accuracy': _percentage(
            previous['correct'] + previous_practice['correct'],
            previous['attempts'] + previous_practice['attempts'],
        ),
        'phish_report_rate': _percentage(
            previous['phishing_correct'] + previous_practice['phishing_correct'],
            previous['phishing_attempts'] + previous_practice['phishing_attempts'],
        ),
    }
    labels = {
        'active_users': ('Total active users', 'users', 'Distinct active users'),
        'labs_completed': ('Labs completed', 'labs', 'Completed lab attempts'),
        'accuracy': (
            'Average accuracy',
            'percentage points',
            'Correct answers ÷ submitted answers',
        ),
        'phish_report_rate': (
            'Phish-report rate',
            'percentage points',
            'Correct phishing identifications ÷ phishing items',
        ),
    }
    metrics = []
    for key, (label, delta_unit, description) in labels.items():
        value = current_values[key]
        change, direction = _change(value, previous_values[key], delta_unit)
        display_unit = '%' if key in {'accuracy', 'phish_report_rate'} and value is not None else ''
        metrics.append({
            'key': key,
            'label': label,
            'description': description,
            'display_value': (
                '—' if value is None
                else f'{value:.1f}' if key in {'accuracy', 'phish_report_rate'}
                else str(value)
            ),
            'unit': display_unit,
            'change': change,
            'direction': direction,
            'sparkline_points': _sparkline_points(sparkline_series[key]),
            'sparkline_label': f'Daily trend for {label.lower()}',
        })
    return {
        'metrics': metrics,
        'has_attempts': (
            current['attempts'] > 0
            or current_in_progress.exists()
            or current_practice_answers.exists()
            or current_practice_rounds.exists()
        ),
        'sample_users': current_values['active_users'],
        'sample_attempts': current['attempts'] + current_practice['attempts'],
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
        'summary': summary if has_data else 'No activity in this period yet.',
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
        include_practice_rounds = difficulty in ('all', 'random')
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
        practice_rows = list(
            _practice_answers_for_period(
                organization_ids,
                date_from,
                date_to,
                difficulty,
                team_id,
            )
            .annotate(period=truncation(
                'submitted_at',
                tzinfo=timezone.get_current_timezone(),
            ))
            .values('period')
            .annotate(
                total=Count('pk'),
                correct=Count('pk', filter=Q(answer=F('scenario__kind'))),
            )
            .order_by('period')
        )
        practice_values = {
            _period_label(row['period']): _percentage(row['correct'], row['total'])
            for row in practice_rows
        }
        totals = {
            lab_difficulty: {
                'correct': sum(
                    row['correct'] for row in rows
                    if row['lab__difficulty'] == lab_difficulty
                ),
                'total': sum(
                    row['total'] for row in rows
                    if row['lab__difficulty'] == lab_difficulty
                ),
            }
            for lab_difficulty, _ in EmailLab.Difficulty.choices
        }
        datasets = [
            {
                'label': label,
                'data': [values.get((period, lab_difficulty)) for period in periods],
            }
            for lab_difficulty, label in EmailLab.Difficulty.choices
        ]
        if include_practice_rounds:
            datasets.append({
                'label': 'Practice rounds',
                'data': [practice_values.get(period) for period in periods],
            })
        summary_parts = [
            f'{label} {_percentage(totals[lab_difficulty]["correct"], totals[lab_difficulty]["total"]):g}%'
            for lab_difficulty, label in EmailLab.Difficulty.choices
            if totals[lab_difficulty]['total']
        ]
        practice_totals = _aggregate_practice_answers(
            _practice_answers_for_period(
                organization_ids,
                date_from,
                date_to,
                difficulty,
                team_id,
            ),
        )
        if practice_totals['attempts']:
            summary_parts.append(
                'Practice rounds '
                f'{_percentage(practice_totals["correct"], practice_totals["attempts"]):g}%'
            )
        return _chart_payload(
            periods,
            datasets,
            bool(rows or practice_rows),
            (
                f'Latest results: {", ".join(summary_parts[:2])}.'
                if summary_parts else 'No attempts yet.'
            ),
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
        labels = [row['lab__title'] for row in rows] or ['No lab attempts']
        datasets = [
            {'label': 'Correct', 'data': [row['correct'] for row in rows] or [0]},
            {'label': 'Incorrect', 'data': [row['incorrect'] for row in rows] or [0]},
        ]
        summary = (
            f'Most attempted: {rows[0]["lab__title"]} ({rows[0]["total"]} attempts).'
            if rows else 'No attempts yet.'
        )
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
        labels = [row['red_flag__label'] for row in rows] or ['No missed red flags']
        datasets = [{'label': 'Missed flags', 'data': [row['misses'] for row in rows] or [0]}]
        summary = (
            f'Most missed: {rows[0]["red_flag__label"]} ({rows[0]["misses"]} misses).'
            if rows else 'No missed red flags yet.'
        )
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
        practice = _aggregate_practice_answers(_practice_answers_for_period(
            organization_ids, date_from, date_to, difficulty, team_id,
        ))
        in_progress = _in_progress_attempts(
            organization_ids, date_from, date_to, difficulty, team_id,
        ).count() + _practice_rounds_started_in_period(
            organization_ids, date_from, date_to, difficulty, team_id,
        ).filter(status=TrainingRound.Status.IN_PROGRESS).count()
        correct = totals['correct'] + practice['correct']
        incorrect = (
            totals['attempts'] - totals['correct']
            + practice['attempts'] - practice['correct']
        )
        values = [correct, incorrect, in_progress]
        return _chart_payload(
            ['Correct', 'Incorrect', 'In progress'],
            [{'label': 'Outcomes', 'data': values}],
            any(values),
            f'Outcomes: {values[0]} correct answers, {values[1]} incorrect answers, '
            f'{values[2]} in-progress sessions.',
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
        summary = 'Accuracy by difficulty.'
        return _chart_payload(labels, [{'label': 'Accuracy', 'data': values}], bool(rows), summary)

    return _cached_report_data(
        'accuracy-by-difficulty', organization_ids, date_from, date_to,
        difficulty, team_id, build,
    )


def get_points_active(organization_ids, date_from, date_to, difficulty='all', team_id=None):
    organization_ids = _normalize_organization_ids(organization_ids)

    def build():
        completed = _attempts_for_period(
            organization_ids, date_from, date_to, difficulty, team_id,
        )
        in_progress = _in_progress_attempts(
            organization_ids, date_from, date_to, difficulty, team_id,
        )
        points_by_week = {
            _period_label(row['week']): row['points'] or 0
            for row in completed.annotate(week=TruncWeek(
                'completed_at',
                tzinfo=timezone.get_current_timezone(),
            ))
            .values('week')
            .annotate(points=Sum('score', filter=Q(is_scored=True)))
            .order_by('week')
        }
        practice_points = (
            _practice_answers_for_period(
                organization_ids, date_from, date_to, difficulty, team_id,
            )
            .annotate(week=TruncWeek(
                'submitted_at',
                tzinfo=timezone.get_current_timezone(),
            ))
            .values('week')
            .annotate(points=Count(
                'pk',
                filter=Q(answer=F('scenario__kind')),
            ))
        )
        for row in practice_points:
            label = _period_label(row['week'])
            points_by_week[label] = points_by_week.get(label, 0) + row['points']
        users_by_week = {}
        activity_sets = (
            (
                completed.annotate(week=TruncWeek(
                    'completed_at',
                    tzinfo=timezone.get_current_timezone(),
                )).values_list('week', 'user_id').distinct()
            ),
            (
                in_progress.annotate(week=TruncWeek(
                    'started_at',
                    tzinfo=timezone.get_current_timezone(),
                )).values_list('week', 'user_id').distinct()
            ),
            (
                _practice_answers_for_period(
                    organization_ids, date_from, date_to, difficulty, team_id,
                ).annotate(week=TruncWeek(
                    'submitted_at',
                    tzinfo=timezone.get_current_timezone(),
                )).values_list('week', 'user_id').distinct()
            ),
            (
                _practice_rounds_started_in_period(
                    organization_ids, date_from, date_to, difficulty, team_id,
                ).annotate(week=TruncWeek(
                    'started_at',
                    tzinfo=timezone.get_current_timezone(),
                )).values_list('week', 'membership__user_id').distinct()
            ),
        )
        for activity_set in activity_sets:
            for week, user_id in activity_set:
                users_by_week.setdefault(_period_label(week), set()).add(user_id)

        labels = _period_labels(date_from, date_to, 'weekly')
        points = [points_by_week.get(label) for label in labels]
        users = [len(users_by_week[label]) if label in users_by_week else None for label in labels]
        active_weeks = set(points_by_week) | set(users_by_week)
        return _chart_payload(
            labels,
            [
                {'label': 'Points earned', 'data': points},
                {'label': 'Active users', 'data': users},
            ],
            bool(active_weeks),
            'Weekly points and active learners for the selected period.',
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


def get_recent_activity(
    organization_ids,
    date_from,
    date_to,
    difficulty='all',
    team_id=None,
    user_ids=None,
):
    organization_ids = _normalize_organization_ids(organization_ids)
    completed = _attempts_for_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    in_progress = _in_progress_attempts(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    if user_ids is not None:
        completed = completed.filter(user_id__in=user_ids)
        in_progress = in_progress.filter(user_id__in=user_ids)
    practice_answers = _practice_answers_for_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    )
    practice_rounds = _practice_rounds_in_scope(
        organization_ids, difficulty, team_id,
    )
    if user_ids is not None:
        practice_answers = practice_answers.filter(user_id__in=user_ids)
        practice_rounds = practice_rounds.filter(membership__user_id__in=user_ids)
    start_at, end_at = _date_bounds(date_from, date_to)

    activity = []
    for attempt in completed.select_related(
        'user__profile', 'lab',
    ).order_by('-completed_at', '-pk')[:25]:
        correct = attempt.verdict == attempt.lab.correct_verdict
        activity.append({
            'kind': 'lab', 'object_id': attempt.pk,
            'user_id': attempt.user_id,
            'name': _display_name(attempt.user),
            'item_title': attempt.lab.title,
            'action': 'Completed lab',
            'result': 'Correct' if correct else 'Incorrect',
            'points': attempt.score if attempt.is_scored else None,
            'timestamp': attempt.completed_at,
        })
    for attempt in in_progress.select_related(
        'user__profile', 'lab',
    ).order_by('-started_at', '-pk')[:25]:
        activity.append({
            'kind': 'lab', 'object_id': attempt.pk,
            'user_id': attempt.user_id,
            'name': _display_name(attempt.user),
            'item_title': attempt.lab.title,
            'action': 'Started lab',
            'result': 'In progress',
            'points': None,
            'timestamp': attempt.started_at,
        })
    for attempt in practice_answers.select_related(
        'user__profile', 'scenario',
    ).order_by('-submitted_at', '-pk')[:25]:
        correct = attempt.answer == attempt.scenario.kind
        activity.append({
            'kind': 'practice', 'object_id': attempt.pk,
            'user_id': attempt.user_id,
            'name': _display_name(attempt.user),
            'item_title': attempt.scenario.title,
            'action': 'Answered practice scenario',
            'result': 'Correct' if correct else 'Incorrect',
            'points': 1 if correct else 0,
            'timestamp': attempt.submitted_at,
        })
    for training_round in practice_rounds.filter(
        started_at__gte=start_at,
        started_at__lt=end_at,
    ).select_related(
        'membership__user__profile',
    ).order_by('-started_at', '-pk')[:25]:
        activity.append({
            'kind': 'round', 'object_id': training_round.pk,
            'user_id': training_round.membership.user_id,
            'name': _display_name(training_round.membership.user),
            'item_title': f'Round {training_round.round_number}',
            'action': 'Started practice round',
            'result': 'In progress',
            'points': None,
            'timestamp': training_round.started_at,
        })
    for training_round in practice_rounds.filter(
        status=TrainingRound.Status.COMPLETED,
        completed_at__gte=start_at,
        completed_at__lt=end_at,
    ).annotate(
        answer_count=Count('attempts'),
    ).select_related(
        'membership__user__profile',
    ).order_by('-completed_at', '-pk')[:25]:
        activity.append({
            'kind': 'round', 'object_id': training_round.pk,
            'user_id': training_round.membership.user_id,
            'name': _display_name(training_round.membership.user),
            'item_title': f'Round {training_round.round_number}',
            'action': 'Completed practice round',
            'result': f'{training_round.answer_count} answers submitted',
            'points': None,
            'timestamp': training_round.completed_at,
        })
    return sorted(
        activity,
        key=lambda row: (row['timestamp'], row['user_id']),
        reverse=True,
    )[:25]


def get_report_tables(
    organization_ids,
    date_from,
    date_to,
    difficulty='all',
    team_id=None,
    activity_user_ids=None,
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
        return {'leaderboard': [], 'at_risk': [], 'recent_activity': []}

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
    practice_period_stats = _practice_answers_for_period(
        organization_ids, date_from, date_to, difficulty, team_id,
    ).filter(
        user_id__in=user_ids,
    ).values('user_id').annotate(
        attempts=Count('pk'),
        correct=Count('pk', filter=Q(answer=F('scenario__kind'))),
        points=Count(
            'scenario_id',
            filter=Q(answer=F('scenario__kind')),
            distinct=True,
        ),
    )
    for row in practice_period_stats:
        stats = period_stats.setdefault(row['user_id'], {
            'attempts': 0,
            'correct': 0,
            'points': 0,
        })
        stats['attempts'] += row['attempts']
        stats['correct'] += row['correct']
        stats['points'] = (stats['points'] or 0) + row['points']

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
    practice_answers = _practice_answers_in_scope(
        organization_ids, difficulty, team_id,
    ).filter(user_id__in=user_ids)
    practice_activity = (
        practice_answers.values('user_id')
        .annotate(last_active=Max('submitted_at'))
        .values_list('user_id', 'last_active')
    )
    for user_id, submitted_at in practice_activity:
        if submitted_at and (
            user_id not in last_active_by_user
            or submitted_at > last_active_by_user[user_id]
        ):
            last_active_by_user[user_id] = submitted_at
    practice_rounds = _practice_rounds_in_scope(
        organization_ids, difficulty, team_id,
    ).filter(membership__user_id__in=user_ids)
    practice_round_activity = (
        practice_rounds.values('membership__user_id')
        .annotate(last_started=Max('started_at'))
        .values_list('membership__user_id', 'last_started')
    )
    for user_id, started_at in practice_round_activity:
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
    for row in (
        _in_progress_in_scope(organization_ids, difficulty, team_id)
        .filter(user_id__in=user_ids)
        .annotate(day=TruncDay('started_at', tzinfo=timezone.get_current_timezone()))
        .values('user_id', 'day')
        .distinct()
    ):
        active_days_by_user.setdefault(row['user_id'], set()).add(row['day'].date())
    for row in (
        practice_answers
        .annotate(day=TruncDay('submitted_at', tzinfo=timezone.get_current_timezone()))
        .values('user_id', 'day')
        .distinct()
    ):
        active_days_by_user.setdefault(row['user_id'], set()).add(row['day'].date())
    for row in (
        practice_rounds
        .annotate(day=TruncDay('started_at', tzinfo=timezone.get_current_timezone()))
        .values('membership__user_id', 'day')
        .distinct()
    ):
        active_days_by_user.setdefault(row['membership__user_id'], set()).add(row['day'].date())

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
    return {
        'leaderboard': leaderboard,
        'at_risk': at_risk,
        'recent_activity': get_recent_activity(
            organization_ids,
            date_from,
            date_to,
            difficulty,
            team_id,
            user_ids=(
                [user_id for user_id in user_ids if user_id in set(activity_user_ids)]
                if activity_user_ids is not None else user_ids
            ),
        ),
    }
