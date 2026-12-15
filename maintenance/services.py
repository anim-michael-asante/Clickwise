from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (
    MaintenanceAuditEvent,
    MaintenanceLock,
    MaintenanceNotification,
    MaintenanceWindow,
)


CURRENT_WINDOW_CACHE_KEY = 'maintenance:current-window:v1'
UPCOMING_WINDOW_CACHE_KEY = 'maintenance:upcoming-window:v1'
LIFECYCLE_CHECK_CACHE_KEY = 'maintenance:lifecycle-check:v1'


def invalidate_window_cache(*, include_lifecycle=True):
    keys = [CURRENT_WINDOW_CACHE_KEY, UPCOMING_WINDOW_CACHE_KEY]
    if include_lifecycle:
        keys.append(LIFECYCLE_CHECK_CACHE_KEY)
    cache.delete_many(keys)


def log_audit(window, action, *, actor=None, ip_address=None, details=None, occurred_at=None):
    return MaintenanceAuditEvent.objects.create(
        window=window,
        actor=actor,
        action=action,
        ip_address=ip_address,
        details=details or {},
        occurred_at=occurred_at or timezone.now(),
    )


def notify_active_users(window, event, *, created_at=None):
    user_ids = get_user_model()._default_manager.filter(
        is_active=True,
    ).values_list('pk', flat=True)
    notifications = [
        MaintenanceNotification(
            recipient_id=user_id,
            window=window,
            event=event,
            created_at=created_at or timezone.now(),
        )
        for user_id in user_ids.iterator(chunk_size=1000)
    ]
    if notifications:
        MaintenanceNotification.objects.bulk_create(
            notifications,
            batch_size=1000,
            ignore_conflicts=True,
        )


def _cached_window(key, builder, *, now=None):
    cached = cache.get(key)
    valid_until = cached.get('valid_until') if cached is not None else None
    if cached is not None and (valid_until is None or now is None or now < valid_until):
        return cached.get('window')
    result = builder()
    if isinstance(result, tuple):
        window, valid_until = result
    else:
        window, valid_until = result, None
    current = now or timezone.now()
    timeout = settings.MAINTENANCE_CACHE_TTL_SECONDS
    if valid_until:
        timeout = min(timeout, max(1, int((valid_until - current).total_seconds())))
    payload = {'window': window, 'valid_until': valid_until}
    cache.set(key, payload, timeout=timeout)
    return window


def _window_snapshot(window):
    return {
        'id': window.pk,
        'title': window.title,
        'message': window.message,
        'start_at': window.start_at,
        'end_at': window.effective_end,
        'updated_at': window.updated_at,
        'status': window.status,
    }


def _record_lifecycle(window, action, event, at):
    log_audit(
        window,
        action,
        details={'source': 'timestamp reconciliation'},
        occurred_at=at,
    )
    notify_active_users(window, event, created_at=at)


def reconcile_due_windows(now=None):
    """Tidy statuses and emit lifecycle notices; enforcement remains time-based."""
    now = now or timezone.now()
    if not cache.add(
        LIFECYCLE_CHECK_CACHE_KEY,
        True,
        timeout=settings.MAINTENANCE_CACHE_TTL_SECONDS,
    ):
        return

    changed = False
    try:
        with transaction.atomic():
            MaintenanceLock.objects.select_for_update().get(singleton_id=1)
            due = list(
                MaintenanceWindow.objects.select_for_update().filter(
                    status=MaintenanceWindow.Status.SCHEDULED,
                    start_at__lte=now,
                ).order_by('start_at', 'pk')
            )
            for window in due:
                effective_end = window.effective_end
                already_ended = effective_end is not None and effective_end <= now
                window.status = (
                    MaintenanceWindow.Status.COMPLETED
                    if already_ended
                    else MaintenanceWindow.Status.ACTIVE
                )
                window.save(update_fields=('status', 'updated_at'))
                _record_lifecycle(
                    window,
                    MaintenanceAuditEvent.Action.STARTED,
                    MaintenanceNotification.Event.STARTED,
                    window.start_at,
                )
                if already_ended:
                    _record_lifecycle(
                        window,
                        MaintenanceAuditEvent.Action.COMPLETED,
                        MaintenanceNotification.Event.ENDED,
                        effective_end,
                    )
                changed = True

            expired = list(
                MaintenanceWindow.objects.select_for_update().filter(
                    status=MaintenanceWindow.Status.ACTIVE,
                    end_at__lte=now,
                ).order_by('end_at', 'pk')
            )
            for window in expired:
                window.status = MaintenanceWindow.Status.COMPLETED
                window.save(update_fields=('status', 'updated_at'))
                _record_lifecycle(
                    window,
                    MaintenanceAuditEvent.Action.COMPLETED,
                    MaintenanceNotification.Event.ENDED,
                    window.end_at,
                )
                changed = True
    except Exception:
        cache.delete(LIFECYCLE_CHECK_CACHE_KEY)
        raise

    if changed:
        invalidate_window_cache(include_lifecycle=False)


def get_current_window(now=None):
    now = now or timezone.now()
    reconcile_due_windows(now)

    def find_current():
        window = (
            MaintenanceWindow.objects.filter(
                status__in=(
                    MaintenanceWindow.Status.SCHEDULED,
                    MaintenanceWindow.Status.ACTIVE,
                ),
                start_at__lte=now,
            )
            .filter(Q(end_at__isnull=True) | Q(end_at__gt=now))
            .filter(Q(ended_early_at__isnull=True) | Q(ended_early_at__gt=now))
            .order_by('-start_at', '-pk')
            .first()
        )
        snapshot = _window_snapshot(window) if window else None
        if window:
            valid_until = window.effective_end
        else:
            next_window = MaintenanceWindow.objects.filter(
                status=MaintenanceWindow.Status.SCHEDULED,
                start_at__gt=now,
            ).order_by('start_at', 'pk').first()
            valid_until = next_window.start_at if next_window else None
        return snapshot, valid_until

    return _cached_window(CURRENT_WINDOW_CACHE_KEY, find_current, now=now if now is not None else None)


def get_upcoming_window(now=None):
    now = now or timezone.now()

    def find_upcoming():
        window = (
            MaintenanceWindow.objects.filter(
                status=MaintenanceWindow.Status.SCHEDULED,
                start_at__gt=now,
                start_at__lte=now + settings.MAINTENANCE_NOTICE_LEAD_TIME,
            )
            .order_by('start_at', 'pk')
            .first()
        )
        return _window_snapshot(window) if window else None

    return _cached_window(UPCOMING_WINDOW_CACHE_KEY, find_upcoming)


def create_lifecycle_event(window, *, action, event, actor=None, ip_address=None, at=None):
    at = at or timezone.now()
    log_audit(window, action, actor=actor, ip_address=ip_address, occurred_at=at)
    notify_active_users(window, event, created_at=at)
