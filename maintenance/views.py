from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import MaintenanceWindowForm, StartNowForm
from .models import MaintenanceAuditEvent, MaintenanceLock, MaintenanceNotification, MaintenanceWindow
from .services import create_lifecycle_event, get_current_window, get_upcoming_window, invalidate_window_cache, log_audit


def _admin_only(view):
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            return HttpResponseForbidden()
        return view(request, *args, **kwargs)
    return wrapped


def _ip(request):
    return request.META.get('REMOTE_ADDR')


@_admin_only
def control(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        now = timezone.now()
        success_message = None
        with transaction.atomic():
            MaintenanceLock.objects.select_for_update().get(singleton_id=1)
            if action == 'start':
                form = StartNowForm(request.POST, auto_id='id_start_%s')
                if form.is_valid():
                    window = MaintenanceWindow(
                        title=form.cleaned_data['title'], message=form.cleaned_data['message'],
                        start_at=now, end_at=form.cleaned_data['end_at'],
                        status=MaintenanceWindow.Status.ACTIVE, created_by=request.user,
                    )
                    try:
                        window.full_clean()
                    except ValidationError as exc:
                        form.add_error(None, exc)
                    else:
                        window.save()
                        log_audit(window, MaintenanceAuditEvent.Action.CREATED, actor=request.user, ip_address=_ip(request))
                        create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.STARTED, event=MaintenanceNotification.Event.STARTED, actor=request.user, ip_address=_ip(request), at=now)
                        invalidate_window_cache()
                        success_message = 'Maintenance is active. Participants can no longer use the portal.'
            elif action == 'schedule':
                form = MaintenanceWindowForm(request.POST, auto_id='id_schedule_%s')
                if form.is_valid():
                    window = form.save(commit=False)
                    window.status = MaintenanceWindow.Status.SCHEDULED
                    window.created_by = request.user
                    if window.start_at and window.start_at <= now:
                        form.add_error('start_at', 'Scheduled maintenance must start in the future.')
                        return _validation_response(request, _control_context(form=form, active_tab='schedule'))
                    try:
                        window.full_clean()
                    except ValidationError as exc:
                        form.add_error(None, exc)
                    else:
                        window.save()
                        create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.CREATED, event=MaintenanceNotification.Event.SCHEDULED, actor=request.user, ip_address=_ip(request))
                        invalidate_window_cache()
                        success_message = 'Maintenance window scheduled.'
            elif action in {'edit', 'cancel', 'end'}:
                window = get_object_or_404(MaintenanceWindow.objects.select_for_update(), pk=request.POST.get('window_id'))
                if action == 'edit' and window.status == MaintenanceWindow.Status.SCHEDULED:
                    form = MaintenanceWindowForm(request.POST, instance=window, auto_id=f'id_edit_{window.pk}_%s')
                    if form.is_valid():
                        window = form.save(commit=False)
                        if window.start_at <= now:
                            form.add_error('start_at', 'Scheduled maintenance must start in the future.')
                            return _validation_response(request, _control_context(edit_form=form, edit_window_id=window.pk, active_tab='schedule'))
                        try:
                            window.full_clean()
                        except ValidationError as exc:
                            form.add_error(None, exc)
                            return _validation_response(request, _control_context(edit_form=form, edit_window_id=window.pk, active_tab='schedule'))
                        window.save()
                        log_audit(window, MaintenanceAuditEvent.Action.EDITED, actor=request.user, ip_address=_ip(request))
                        invalidate_window_cache()
                        success_message = 'Scheduled maintenance window updated.'
                elif action == 'cancel' and window.status == MaintenanceWindow.Status.SCHEDULED:
                    window.status = MaintenanceWindow.Status.CANCELLED
                    window.cancelled_by, window.cancelled_at = request.user, now
                    window.save(update_fields=('status', 'cancelled_by', 'cancelled_at', 'updated_at'))
                    create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.CANCELLED, event=MaintenanceNotification.Event.CANCELLED, actor=request.user, ip_address=_ip(request))
                    invalidate_window_cache()
                    success_message = 'Scheduled maintenance window cancelled.'
                elif action == 'end' and window.status == MaintenanceWindow.Status.ACTIVE:
                    window.ended_early_at = now
                    window.status = MaintenanceWindow.Status.COMPLETED
                    window.save(update_fields=('status', 'ended_early_at', 'updated_at'))
                    create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.ENDED_EARLY, event=MaintenanceNotification.Event.ENDED, actor=request.user, ip_address=_ip(request))
                    invalidate_window_cache()
                    success_message = 'Maintenance ended. Participant access has resumed.'
                else:
                    return HttpResponseForbidden()
            else:
                return HttpResponseForbidden()
        if success_message:
            return _mutation_response(request, success_message, active_tab='schedule' if action == 'schedule' else 'start')
        if action == 'edit':
            return _validation_response(request, _control_context(edit_form=form, edit_window_id=window.pk, active_tab='schedule'))
        if action == 'start':
            return _validation_response(request, _control_context(start_form=form, active_tab='start'))
        return _validation_response(request, _control_context(form=form, active_tab='schedule'))
    return render(request, 'maintenance/control.html', _control_context(page_number=request.GET.get('windows_page', 1)))


def _mutation_response(request, message, *, active_tab='start'):
    if request.headers.get('HX-Request') == 'true':
        return render(request, 'maintenance/_control_content.html', _control_context(feedback=message, active_tab=active_tab))
    messages.success(request, message)
    return redirect('maintenance:control')


def _validation_response(request, context):
    template = 'maintenance/_control_content.html' if request.headers.get('HX-Request') == 'true' else 'maintenance/control.html'
    return render(request, template, context, status=400)


def _control_context(form=None, start_form=None, *, active_tab='start', feedback=None, edit_form=None, edit_window_id=None, page_number=1):
    windows_page = Paginator(MaintenanceWindow.objects.all(), 20).get_page(page_number)
    windows = list(windows_page.object_list)
    for item in windows:
        item.edit_form = edit_form if item.pk == edit_window_id else MaintenanceWindowForm(instance=item, auto_id=f'id_edit_{item.pk}_%s')
    next_hour = (timezone.localtime(timezone.now()) + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    return {
        'form': form or MaintenanceWindowForm(auto_id='id_schedule_%s', initial={'start_at': next_hour}),
        'start_form': start_form or StartNowForm(auto_id='id_start_%s', initial={
            'title': 'Maintenance in progress',
            'message': 'We are performing maintenance. Please check back soon.',
        }),
        'current_window': get_current_window(),
        'upcoming_window': get_upcoming_window(),
        'windows': windows,
        'windows_page': windows_page,
        'audit_events': MaintenanceAuditEvent.objects.select_related('window', 'actor')[:50],
        'site_timezone': timezone.get_current_timezone_name(),
        'active_tab': active_tab,
        'feedback': feedback,
        'status_choices': MaintenanceWindow.Status.choices,
    }


@login_required
@require_GET
def status(request):
    bucket = int(timezone.now().timestamp() // 60)
    key = f'maintenance-poll-count:{request.user.pk}:{bucket}'
    if not cache.add(key, 1, 60):
        try:
            count = cache.incr(key)
        except ValueError:
            if not cache.add(key, 1, 60):
                count = cache.incr(key)
            else:
                count = 1
        if count > settings.MAINTENANCE_POLL_LIMIT:
            return HttpResponse(status=429)
    response = render(request, 'maintenance/notice.html', {
        'maintenance_window': get_current_window(),
        'upcoming_window': get_upcoming_window(),
    })
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@require_POST
def notifications_read(request):
    MaintenanceNotification.objects.filter(recipient=request.user, read_at__isnull=True).update(read_at=timezone.now())
    from game.models import TrainingNotification
    TrainingNotification.objects.filter(recipient=request.user, read_at__isnull=True).update(read_at=timezone.now())
    if request.headers.get('HX-Request') == 'true':
        return HttpResponse(status=204)
    notification_side = request.POST.get('side')
    if not request.user.is_staff:
        notification_side = 'participant'
    if notification_side not in {'admin', 'participant'}:
        notification_side = None
    url = reverse('game:notifications')
    if notification_side:
        url = f'{url}?side={notification_side}'
    return redirect(url)
