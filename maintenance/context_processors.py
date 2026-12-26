import logging
from django.utils import timezone

from .models import MaintenanceNotification
from .services import get_current_window, get_upcoming_window
from game.notification_feed import get_notification_feed, group_notification_items

logger = logging.getLogger(__name__)


def maintenance_context(request):
    if not request.user.is_authenticated:
        return {}
    try:
        current = get_current_window()
        upcoming = get_upcoming_window()
        items, unread_count = get_notification_feed(request.user)
        return {
            'maintenance_current_window': current,
            'maintenance_upcoming_window': upcoming,
            'notification_items': items,
            'latest_notifications': items[:5],
            'latest_notification_groups': group_notification_items(items[:5]),
            'all_notifications_unread_count': unread_count,
            'maintenance_site_timezone': timezone.get_current_timezone_name(),
        }
    except Exception:
        logger.exception('Could not load maintenance notice context.')
        return {}
