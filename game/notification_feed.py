import logging
from datetime import timedelta

from django.db import DatabaseError
from django.utils import timezone

from maintenance.models import MaintenanceNotification

from .models import TrainingNotification

logger = logging.getLogger(__name__)


def _short_message(value, limit=150):
    value = ' '.join((value or '').split())
    if len(value) > limit:
        return f'{value[:limit - 1].rstrip()}…'
    return value


def _time_ago(value, now):
    seconds = max(0, int((now - value).total_seconds()))
    if seconds < 60:
        return 'just now'
    minutes = seconds // 60
    if minutes < 60:
        return f'{minutes} minute{"s" if minutes != 1 else ""} ago'
    hours = minutes // 60
    if hours < 24:
        return f'{hours} hour{"s" if hours != 1 else ""} ago'
    days = hours // 24
    if days < 30:
        return f'{days} day{"s" if days != 1 else ""} ago'
    months = days // 30
    if months < 12:
        return f'{months} month{"s" if months != 1 else ""} ago'
    years = days // 365
    return f'{years} year{"s" if years != 1 else ""} ago'


def get_notification_feed(user):
    """Return the user's merged, newest-first notification list and unread count."""
    now = timezone.now()
    items = []

    maintenance = MaintenanceNotification.objects.filter(
        recipient=user,
    ).select_related('window')
    maintenance_by_window = {}
    for notice in maintenance:
        row = maintenance_by_window.setdefault(notice.window_id, {
            'latest': notice,
            'has_unread': False,
        })
        row['has_unread'] = row['has_unread'] or notice.read_at is None
        if (notice.created_at, notice.pk) > (row['latest'].created_at, row['latest'].pk):
            row['latest'] = notice

    for row in maintenance_by_window.values():
        notice = row['latest']
        event = notice.event
        if event == MaintenanceNotification.Event.ENDED:
            title = 'Maintenance ended'
            message = f'Maintenance is complete and the service is back. {notice.window.title}'
        elif event == MaintenanceNotification.Event.CANCELLED:
            title = 'Maintenance cancelled'
            message = f'{notice.window.title} was cancelled.'
        elif event == MaintenanceNotification.Event.STARTED:
            title = 'Maintenance started'
            message = f'{notice.window.title}: {notice.window.message}'
        else:
            title = 'Maintenance scheduled'
            message = f'{notice.window.title}: {notice.window.message}'
        items.append({
            'kind': 'maintenance',
            'id': notice.pk,
            'window_id': notice.window_id,
            'icon': 'wrench',
            'type_label': 'Maintenance',
            'title': title,
            'message': _short_message(message),
            'created_at': notice.created_at,
            'read_at': None if row['has_unread'] else notice.read_at,
            'unread': row['has_unread'],
            'time_ago': _time_ago(notice.created_at, now),
        })

    try:
        training = TrainingNotification.objects.filter(
            recipient=user,
        ).select_related('schedule__lab')
        for notice in training:
            if notice.cancelled_at or notice.schedule_id is None:
                message = f'{notice.training_name} was cancelled.'
            else:
                message = f'{notice.training_name} · starts {timezone.localtime(notice.scheduled_at):%b %d, %H:%M %Z}'
            items.append({
                'kind': 'training',
                'id': notice.pk,
                'icon': 'book-open',
                'type_label': 'Training',
                'title': notice.title,
                'message': _short_message(message),
                'created_at': notice.created_at,
                'read_at': notice.read_at,
                'unread': notice.read_at is None,
                'time_ago': _time_ago(notice.created_at, now),
            })
    except DatabaseError:
        logger.exception('Could not load training notifications into the unified feed.')

    items.sort(key=lambda item: (item['created_at'], item['kind'], item['id']), reverse=True)
    for item in items:
        item['group'] = 'New' if item['created_at'] >= now - timedelta(hours=24) else 'Earlier'
    return items, sum(item['unread'] for item in items)


def group_notification_items(items):
    return [
        {'label': label, 'items': [item for item in items if item['group'] == label]}
        for label in ('New', 'Earlier')
        if any(item['group'] == label for item in items)
    ]


def notification_detail_context(kind, notice):
    now = timezone.now()
    if kind == 'maintenance':
        if notice.event == MaintenanceNotification.Event.ENDED:
            title = 'Maintenance ended'
            message = f'Maintenance is complete and the service is back. {notice.window.title}'
        elif notice.event == MaintenanceNotification.Event.CANCELLED:
            title = 'Maintenance cancelled'
            message = f'{notice.window.title} was cancelled.'
        else:
            title = f'Maintenance {notice.get_event_display().lower()}'
            message = f'{notice.window.title}: {notice.window.message}'
        occurred_at = notice.created_at
    else:
        title = notice.title
        message = notice.training_name
        occurred_at = notice.scheduled_at
    return {
        'notification': {
            'title': title,
            'message': message,
            'created_at': occurred_at,
            'time_ago': _time_ago(occurred_at, now),
        },
        'page_title': title,
    }
