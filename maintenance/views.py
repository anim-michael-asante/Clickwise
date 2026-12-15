from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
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
        with transaction.atomic():
            MaintenanceLock.objects.select_for_update().get(singleton_id=1)
            if action == 'start':
                form = StartNowForm(request.POST)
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
                        return redirect('maintenance:control')
            elif action == 'schedule':
                form = MaintenanceWindowForm(request.POST)
                if form.is_valid():
                    window = form.save(commit=False)
                    window.status = MaintenanceWindow.Status.SCHEDULED
                    window.created_by = request.user
                    if window.start_at and window.start_at <= now:
                        form.add_error('start_at', 'Scheduled maintenance must start in the future.')
                        return render(request, 'maintenance/control.html', _control_context(form=form), status=400)
                    try:
                        window.full_clean()
                    except ValidationError as exc:
                        form.add_error(None, exc)
                    else:
                        window.save()
                        log_audit(window, MaintenanceAuditEvent.Action.CREATED, actor=request.user, ip_address=_ip(request))
                        create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.CREATED, event=MaintenanceNotification.Event.SCHEDULED, actor=request.user, ip_address=_ip(request))
                        invalidate_window_cache()
                        return redirect('maintenance:control')
            elif action in {'edit', 'cancel', 'end'}:
                window = get_object_or_404(MaintenanceWindow.objects.select_for_update(), pk=request.POST.get('window_id'))
                if action == 'edit' and window.status == MaintenanceWindow.Status.SCHEDULED:
                    form = MaintenanceWindowForm(request.POST, instance=window)
                    if form.is_valid():
                        window = form.save(commit=False)
                        if window.start_at <= now:
                            form.add_error('start_at', 'Scheduled maintenance must start in the future.')
                            return render(request, 'maintenance/control.html', _control_context(form=form), status=400)
                        try:
                            window.full_clean()
                        except ValidationError as exc:
                            form.add_error(None, exc)
                            return render(request, 'maintenance/control.html', _control_context(form=form), status=400)
                        window.save()
                        log_audit(window, MaintenanceAuditEvent.Action.EDITED, actor=request.user, ip_address=_ip(request))
                        invalidate_window_cache()
                        return redirect('maintenance:control')
                elif action == 'cancel' and window.status == MaintenanceWindow.Status.SCHEDULED:
                    window.status = MaintenanceWindow.Status.CANCELLED
                    window.cancelled_by, window.cancelled_at = request.user, now
                    window.save(update_fields=('status', 'cancelled_by', 'cancelled_at', 'updated_at'))
                    log_audit(window, MaintenanceAuditEvent.Action.CANCELLED, actor=request.user, ip_address=_ip(request))
                    create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.CANCELLED, event=MaintenanceNotification.Event.CANCELLED, actor=request.user, ip_address=_ip(request))
                    invalidate_window_cache()
                    return redirect('maintenance:control')
                elif action == 'end' and window.status == MaintenanceWindow.Status.ACTIVE:
                    window.ended_early_at = now
                    window.status = MaintenanceWindow.Status.COMPLETED
                    window.save(update_fields=('status', 'ended_early_at', 'updated_at'))
                    log_audit(window, MaintenanceAuditEvent.Action.ENDED_EARLY, actor=request.user, ip_address=_ip(request))
                    create_lifecycle_event(window, action=MaintenanceAuditEvent.Action.ENDED_EARLY, event=MaintenanceNotification.Event.ENDED, actor=request.user, ip_address=_ip(request))
                    invalidate_window_cache()
                    return redirect('maintenance:control')
                else:
                    return HttpResponseForbidden()
            else:
                return HttpResponseForbidden()
        if action == 'start':
            return render(request, 'maintenance/control.html', _control_context(start_form=form), status=400)
        return render(request, 'maintenance/control.html', _control_context(form=form), status=400)
    return render(request, 'maintenance/control.html', _control_context())


def _control_context(form=None, start_form=None):
    windows = list(MaintenanceWindow.objects.all()[:50])
    for item in windows:
        item.edit_form = MaintenanceWindowForm(instance=item)
    return {
        'form': form or MaintenanceWindowForm(),
        'start_form': start_form or StartNowForm(),
        'current_window': get_current_window(),
        'upcoming_window': get_upcoming_window(),
        'windows': windows,
        'audit_events': MaintenanceAuditEvent.objects.select_related('window', 'actor')[:50],
        'site_timezone': timezone.get_current_timezone_name(),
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
    return HttpResponse(status=204)
