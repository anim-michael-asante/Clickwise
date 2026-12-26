from datetime import timedelta
import csv
import io
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.core.paginator import EmptyPage, Paginator
from django.db.models import Q
from django.http import (
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotFound,
    JsonResponse,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from game.models import Organization, OrganizationMembership, ScenarioAttempt, Team, TrainingRound
from learn.models import LabAttempt

from .forms import ReportFilterForm
from .pdf import render_pdf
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


TABLE_PARAMS = {'leaderboard_sort', 'leaderboard_page', 'at_risk_page', 'activity_page'}
LEADERBOARD_SORTS = {
    'rank', 'points', '-points', 'accuracy', '-accuracy',
    'streak', '-streak', 'last_active', '-last_active', 'name', '-name',
}
def reports_staff_required(view):
    @wraps(view)
    def wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_staff:
            return HttpResponseForbidden('Staff access is required.')
        return view(request, *args, **kwargs)

    return wrapped_view


def _report_scope(user):
    if user.is_superuser:
        return Organization.objects.order_by('name'), None
    membership = (
        OrganizationMembership.objects
        .filter(
            user=user,
            is_active=True,
            role=OrganizationMembership.Role.ADMIN,
        )
        .select_related('organization')
        .order_by('organization__name', 'organization_id')
        .first()
    )
    if membership is None:
        raise PermissionDenied
    return Organization.objects.filter(pk=membership.organization_id), membership.organization


def _sort_leaderboard(rows, sort):
    if sort in {'rank', 'points'}:
        return rows
    if sort == '-points':
        return sorted(rows, key=lambda row: (row['points'], row['name'].casefold()))
    if sort == 'accuracy':
        return sorted(
            rows,
            key=lambda row: (
                row['accuracy'] is not None,
                row['accuracy'] if row['accuracy'] is not None else 0,
            ),
            reverse=True,
        )
    if sort == '-accuracy':
        return sorted(
            rows,
            key=lambda row: (
                row['accuracy'] is None,
                row['accuracy'] if row['accuracy'] is not None else 0,
            ),
        )
    if sort == 'streak':
        return sorted(rows, key=lambda row: row['streak'], reverse=True)
    if sort == '-streak':
        return sorted(rows, key=lambda row: row['streak'])
    if sort == 'last_active':
        return sorted(
            rows,
            key=lambda row: (row['last_active'] is not None, row['last_active']),
            reverse=True,
        )
    if sort == '-last_active':
        return sorted(
            rows,
            key=lambda row: (row['last_active'] is None, row['last_active']),
        )
    if sort == 'name':
        return sorted(rows, key=lambda row: row['name'].casefold())
    return sorted(rows, key=lambda row: row['name'].casefold(), reverse=True)


def _query_url(request, key, value):
    query = request.GET.copy()
    query[key] = str(value)
    if key == 'leaderboard_sort':
        query['leaderboard_page'] = '1'
    return f'?{query.urlencode()}'


def _mark_form_errors(form):
    for field_name in form.errors:
        if field_name in form.fields:
            form.fields[field_name].widget.attrs.update({
                'aria-invalid': 'true',
                'aria-describedby': f'id_{field_name}_errors',
            })


def _report_context(request, allowed_extra_params=(), include_tables=True):
    organizations, fixed_organization = _report_scope(request.user)
    data = request.GET.copy()
    data.setdefault('date_range', '30')
    data.setdefault('difficulty', 'all')
    form = ReportFilterForm(
        data,
        user=request.user,
        accessible_organizations=organizations,
    )
    valid = form.is_valid()
    allowed_keys = set(form.fields) | set(allowed_extra_params)
    if include_tables:
        allowed_keys |= TABLE_PARAMS
    if set(request.GET.keys()) - allowed_keys:
        form.add_error(None, 'Unsupported report filter.')
        valid = False
    for field_name in set(request.GET.keys()) & allowed_keys:
        if len(request.GET.getlist(field_name)) > 1:
            form.add_error(None, 'Use only one value for this filter.')
            valid = False

    sort = request.GET.get('leaderboard_sort', 'points')
    if include_tables and sort not in LEADERBOARD_SORTS:
        form.add_error(None, 'Choose a supported leaderboard sort.')
        valid = False
    page_values = {}
    if include_tables:
        for key in ('leaderboard_page', 'at_risk_page', 'activity_page'):
            raw_page = request.GET.get(key, '1')
            if not raw_page.isdecimal() or int(raw_page) < 1:
                form.add_error(None, 'Choose a valid table page.')
                valid = False
            else:
                page_values[key] = int(raw_page)
    if not valid:
        _mark_form_errors(form)
        return {'form': form, 'metrics': [], 'has_attempts': False}, 400

    filters = form.cleaned_data
    if filters['date_range'] == 'custom':
        date_from = filters['date_from']
        date_to = filters['date_to']
    else:
        date_to = timezone.localdate()
        date_from = date_to - timedelta(days=int(filters['date_range']) - 1)

    selected_organization = (
        filters.get('organization') if request.user.is_superuser else fixed_organization
    )
    organization_ids = (
        [selected_organization.pk]
        if selected_organization
        else list(organizations.values_list('pk', flat=True))
    )
    team = filters.get('team')
    activity_user = filters.get('activity_user')
    period_days = (date_to - date_from).days + 1
    filter_values = {
        'difficulty': filters['difficulty'],
        'team_id': team.pk if team else None,
    }
    report_data = get_kpi_metrics(
        organization_ids,
        date_from,
        date_to,
        **filter_values,
    )
    context = {
        'form': form,
        'metrics': report_data['metrics'],
        'has_attempts': report_data['has_attempts'],
        'date_from': date_from,
        'date_to': date_to,
        'active_date_range': (
            f'{date_from:%b} {date_from.day} – {date_to:%b} {date_to.day}, {date_to.year}'
        ),
        'report_organization_name': (
            selected_organization.name if selected_organization else 'All organizations'
        ),
        'has_active_filters': (
            filters['date_range'] != '30'
            or filters['difficulty'] != 'all'
            or bool(team)
            or bool(request.user.is_superuser and selected_organization)
        ),
        'previous_period_label': f'previous {period_days} days',
        'small_sample_warning': (
            f"Based on {report_data['sample_users']} "
            f"{'user' if report_data['sample_users'] == 1 else 'users'} and "
            f"{report_data['sample_attempts']} "
            f"{'attempt' if report_data['sample_attempts'] == 1 else 'attempts'}, interpret with care."
            if report_data['sample_users'] < 5 or report_data['sample_attempts'] < 20
            else ''
        ),
        'organization_ids': organization_ids,
        'difficulty': filters['difficulty'],
        'team_id': team.pk if team else None,
        'filter_values': filter_values,
    }
    if not include_tables:
        return context, 200

    tables = get_report_tables(
        organization_ids,
        date_from,
        date_to,
        **filter_values,
        activity_user_ids=[activity_user.pk] if activity_user else None,
    )
    leaderboard_rows = _sort_leaderboard(tables['leaderboard'], sort)
    table_contexts = (
        ('leaderboard', 'leaderboard_page', leaderboard_rows),
        ('at_risk', 'at_risk_page', tables['at_risk']),
        ('activity', 'activity_page', tables['recent_activity']),
    )
    for table_name, page_key, rows in table_contexts:
        paginator = Paginator(rows, 10)
        try:
            page = paginator.page(page_values[page_key])
        except EmptyPage:
            form.add_error(None, 'That table page does not exist.')
            _mark_form_errors(form)
            return {'form': form, 'metrics': [], 'has_attempts': False}, 400
        context[f'{table_name}_page'] = page
        context[f'{table_name}_page_urls'] = {
            'previous': (
                _query_url(request, page_key, page.previous_page_number())
                if page.has_previous() else None
            ),
            'next': (
                _query_url(request, page_key, page.next_page_number())
                if page.has_next() else None
            ),
        }
    context['leaderboard_sort'] = sort
    context['recent_activity'] = context['activity_page'].object_list
    context['activity_page_urls'] = {
        'previous': (
            _query_url(request, 'activity_page', context['activity_page'].previous_page_number())
            if context['activity_page'].has_previous() else None
        ),
        'next': (
            _query_url(request, 'activity_page', context['activity_page'].next_page_number())
            if context['activity_page'].has_next() else None
        ),
    }
    context['learner_options'] = form.fields['activity_user'].queryset
    context['activity_user_id'] = activity_user.pk if activity_user else ''
    context['leaderboard_sort_links'] = {
        'rank': _query_url(request, 'leaderboard_sort', 'rank'),
        'points': _query_url(
            request, 'leaderboard_sort',
            '-points' if sort == 'points' else 'points',
        ),
        'accuracy': _query_url(
            request, 'leaderboard_sort',
            '-accuracy' if sort == 'accuracy' else 'accuracy',
        ),
        'streak': _query_url(
            request, 'leaderboard_sort',
            '-streak' if sort == 'streak' else 'streak',
        ),
        'last_active': _query_url(
            request, 'leaderboard_sort',
            '-last_active' if sort == 'last_active' else 'last_active',
        ),
        'name': _query_url(
            request, 'leaderboard_sort',
            '-name' if sort == 'name' else 'name',
        ),
    }
    return context, 200


def _set_private_response_headers(response):
    response['Cache-Control'] = 'private, no-store'
    return response


@reports_staff_required
def dashboard(request):
    context, status = _report_context(request)
    context['active_section'] = 'reports'
    return _set_private_response_headers(
        render(request, 'reports/dashboard.html', context, status=status),
    )


@reports_staff_required
def kpis(request):
    context, status = _report_context(request)
    return _set_private_response_headers(
        render(
            request,
            'reports/partials/dashboard_content.html',
            context,
            status=status,
        ),
    )


def _chart_response(request, service, allowed_extra_params=()):
    context, status = _report_context(
        request,
        allowed_extra_params=allowed_extra_params,
        include_tables=False,
    )
    if status != 200:
        return JsonResponse({'error': 'Invalid report filters.'}, status=400)
    options = dict(context['filter_values'])
    if 'granularity' in allowed_extra_params:
        granularity = request.GET.get('granularity', 'daily')
        if granularity not in {'daily', 'weekly'}:
            return JsonResponse({'error': 'Unsupported chart granularity.'}, status=400)
        options['granularity'] = granularity
    data = service(
        context['organization_ids'],
        context['date_from'],
        context['date_to'],
        **options,
    )
    return _set_private_response_headers(JsonResponse(data))


@reports_staff_required
@require_GET
def accuracy_trend(request):
    return _chart_response(request, get_accuracy_trend, ('granularity',))


@reports_staff_required
@require_GET
def attempts_by_lab(request):
    return _chart_response(request, get_attempts_by_lab)


@reports_staff_required
@require_GET
def missed_flags(request):
    return _chart_response(request, get_missed_flags)


@reports_staff_required
@require_GET
def outcomes(request):
    return _chart_response(request, get_outcomes)


@reports_staff_required
@require_GET
def accuracy_by_difficulty(request):
    return _chart_response(request, get_accuracy_by_difficulty)


@reports_staff_required
@require_GET
def points_active(request):
    return _chart_response(request, get_points_active)


def _report_pdf_lines(context):
    organizations = Organization.objects.filter(
        pk__in=context['organization_ids'],
    ).order_by('name')
    organization_names = ', '.join(organizations.values_list('name', flat=True))
    team = context['form'].cleaned_data.get('team')
    difficulty = dict(context['form'].fields['difficulty'].choices).get(
        context['difficulty'],
    )
    lines = [
        ('Clickwise Admin Report', 20, True),
        (f'Workspace: {organization_names or "No workspace"}', 10, False),
        (f"Period: {context['date_from']} to {context['date_to']}", 10, False),
        (
            f'Filters: {difficulty}; {team.name if team else "All teams"}',
            10,
            False,
        ),
        (f"Generated: {timezone.localtime():%b %d, %Y %H:%M %Z}", 9, False),
        ('', 9, False),
        ('Key performance indicators', 14, True),
    ]
    for metric in context['metrics']:
        lines.append((
            f"{metric['label']}: {metric['display_value']}{metric['unit']} "
            f"({metric['change']} vs previous period)",
            10,
            False,
        ))

    lines.extend([('', 9, False), ('Chart summaries', 14, True)])
    chart_services = (
        ('Accuracy over time', get_accuracy_trend, {}),
        ('Attempts per lab', get_attempts_by_lab, {}),
        ('Most-missed red flags', get_missed_flags, {}),
        ('Attempt outcomes', get_outcomes, {}),
        ('Accuracy by difficulty', get_accuracy_by_difficulty, {}),
        ('Points and active users', get_points_active, {}),
    )
    for chart_name, service, options in chart_services:
        chart_data = service(
            context['organization_ids'],
            context['date_from'],
            context['date_to'],
            **context['filter_values'],
            **options,
        )
        lines.append((chart_name, 11, True))
        lines.append((chart_data['summary'], 9, False))
        for dataset in chart_data['datasets']:
            for label, value in zip(chart_data['labels'], dataset['data']):
                if value is not None:
                    lines.append((
                        f"{label}: {dataset['label']} {value}",
                        8,
                        False,
                    ))

    lines.extend([('', 9, False), ('Recent learner activity', 14, True)])
    if context['recent_activity']:
        for activity in context['recent_activity']:
            timestamp = timezone.localtime(activity['timestamp']).strftime('%b %d, %Y %H:%M')
            result = f"; {activity['result']}"
            if activity['points'] is not None:
                result += f"; {activity['points']} points"
            lines.append((
                f"{timestamp} | {activity['name']} | {activity['action']} "
                f"| {activity['item_title']}{result}",
                9,
                False,
            ))
    else:
        lines.append(('No learner activity in this period.', 9, False))

    lines.extend([('', 9, False), ('Leaderboard', 14, True)])
    for row in context['leaderboard_page'].paginator.object_list:
        accuracy = f"{row['accuracy']:.1f}%" if row['accuracy'] is not None else 'No completed labs'
        lines.append((
            f"{row['rank']}. {row['name']} | {row['points']} points | "
            f"{accuracy} | {row['streak']} day streak",
            9,
            False,
        ))
    if not context['leaderboard_page'].paginator.object_list:
        lines.append(('No participants match these filters.', 9, False))

    lines.extend([('', 9, False), ('At-risk users', 14, True)])
    for row in context['at_risk_page'].paginator.object_list:
        lines.append((
            f"{row['name']} | {row['accuracy'] if row['accuracy'] is not None else 'No completed labs'} "
            f"| {', '.join(row['risk_reasons'])}",
            9,
            False,
        ))
    if not context['at_risk_page'].paginator.object_list:
        lines.append(('No users currently meet the at-risk criteria.', 9, False))
    lines.append(('Reminder delivery is not configured; no message was sent.', 8, False))
    return lines


@reports_staff_required
@require_GET
def export_pdf(request):
    context, status = _report_context(request)
    if status != 200:
        return HttpResponse('Invalid report filters.', status=400)
    response = HttpResponse(
        render_pdf(_report_pdf_lines(context)),
        content_type='application/pdf',
    )
    response['Content-Disposition'] = 'attachment; filename="clickwise-admin-report.pdf"'
    return _set_private_response_headers(response)


class _Echo:
    def write(self, value):
        return value


def _safe_csv_cell(value):
    """Keep spreadsheet applications from evaluating untrusted text as a formula."""
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return f"'{value}"
    return value


@reports_staff_required
@require_GET
def export_csv(request):
    context, status = _report_context(request)
    if status != 200:
        return HttpResponse('Invalid report filters.', status=400)
    writer = csv.writer(_Echo())

    def write_row(values):
        return writer.writerow([_safe_csv_cell(value) for value in values])

    def rows():
        yield '\ufeff'
        yield write_row(['Clickwise Admin Report'])
        yield write_row(['Period', context['date_from'], context['date_to']])
        yield write_row([])
        yield write_row(['Metric', 'Value', 'Change'])
        for metric in context['metrics']:
            yield write_row([metric['label'], f"{metric['display_value']}{metric['unit']}", metric['change']])
        yield write_row([])
        yield write_row(['Chart data'])
        for chart_name, service in (
            ('Accuracy over time', get_accuracy_trend),
            ('Attempts per lab', get_attempts_by_lab),
            ('Most-missed red flags', get_missed_flags),
            ('Attempt outcomes', get_outcomes),
            ('Accuracy by difficulty', get_accuracy_by_difficulty),
            ('Points and active users', get_points_active),
        ):
            chart = service(
                context['organization_ids'], context['date_from'], context['date_to'],
                **context['filter_values'],
            )
            yield write_row([chart_name, chart['summary']])
            yield write_row(['Name', *[dataset['label'] for dataset in chart['datasets']]])
            for index, label in enumerate(chart['labels']):
                yield write_row([label, *[dataset['data'][index] for dataset in chart['datasets']]])
        yield write_row([])
        yield write_row(['Recent learner activity'])
        yield write_row(['When', 'User', 'Action', 'Training item', 'Result', 'Points'])
        for row in context['recent_activity']:
            yield write_row([row['timestamp'], row['name'], row['action'], row['item_title'], row['result'], row['points']])
        yield write_row([])
        yield write_row(['Leaderboard'])
        yield write_row(['Rank', 'User', 'Points', 'Accuracy', 'Streak', 'Last active'])
        for row in context['leaderboard_page'].object_list:
            yield write_row([row['rank'], row['name'], row['points'], row['accuracy'], row['streak'], row['last_active']])
        yield write_row([])
        yield write_row(['At-risk users'])
        yield write_row(['User', 'Accuracy', 'Last active', 'Reason'])
        for row in context['at_risk_page'].object_list:
            yield write_row([row['name'], row['accuracy'], row['last_active'], ', '.join(row['risk_reasons'])])
    response = StreamingHttpResponse(rows(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="clickwise-admin-report.csv"'
    return _set_private_response_headers(response)


@reports_staff_required
@require_GET
def activity_detail(request, kind, object_id):
    organizations, fixed = _report_scope(request.user)
    org_ids = list(organizations.values_list('pk', flat=True)) if request.user.is_superuser else [fixed.pk]
    if kind == 'lab':
        scoped_user_ids = OrganizationMembership.objects.filter(
            organization_id__in=org_ids, role=OrganizationMembership.Role.PARTICIPANT, is_active=True,
        ).values('user_id')
        item = get_object_or_404(
            LabAttempt.objects.select_related('user', 'lab').filter(pk=object_id)
            .filter(Q(organization_id__in=org_ids) | Q(organization__isnull=True, user_id__in=scoped_user_ids)),
        )
        title = item.lab.title
        result = item.get_status_display() if item.status == LabAttempt.Status.IN_PROGRESS else ('Correct' if item.verdict == item.lab.correct_verdict else 'Incorrect')
        timestamp = item.completed_at or item.started_at
    elif kind == 'practice':
        item = get_object_or_404(ScenarioAttempt.objects.select_related('user', 'scenario', 'training_round__membership'), pk=object_id, training_round__membership__organization_id__in=org_ids, is_legacy_duplicate=False)
        title = item.scenario.title
        result = 'Correct' if item.answer == item.scenario.kind else 'Incorrect'
        timestamp = item.submitted_at
    elif kind == 'round':
        item = get_object_or_404(TrainingRound.objects.select_related('membership__user'), pk=object_id, membership__organization_id__in=org_ids)
        title = f'Practice round {item.round_number}'
        result = item.get_status_display()
        timestamp = item.completed_at or item.started_at
    else:
        return HttpResponseNotFound('Activity not found.')
    return _set_private_response_headers(render(request, 'reports/activity_detail.html', {
        'active_section': 'reports', 'item': item, 'item_title': title,
        'activity_result': result, 'activity_timestamp': timestamp,
        'is_lab_activity': kind == 'lab',
        'activity_user': item.user if kind != 'round' else item.membership.user,
    }))


@reports_staff_required
@require_POST
def send_reminder(request, user_id):
    organizations, fixed_organization = _report_scope(request.user)
    if request.user.is_superuser:
        organization_id = request.POST.get('organization')
        accessible = organizations
        if organization_id:
            if not organization_id.isdecimal():
                return HttpResponseNotFound('Participant not found.')
            accessible = accessible.filter(pk=organization_id)
        organization_ids = list(accessible.values_list('pk', flat=True))
    else:
        organization_ids = [fixed_organization.pk]
    if not organization_ids:
        return HttpResponseNotFound('Participant not found.')
    member = OrganizationMembership.objects.filter(
        organization_id__in=organization_ids,
        user_id=user_id,
        role=OrganizationMembership.Role.PARTICIPANT,
        is_active=True,
    ).exists()
    if not member:
        return HttpResponseNotFound('Participant not found.')
    response = render(
        request,
        'reports/partials/reminder_unavailable.html',
        status=503,
    )
    return _set_private_response_headers(response)
