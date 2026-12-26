import logging
from django.utils import timezone

from .models import MaintenanceNotification
from .services import get_current_window, get_upcoming_window
from game.models import TrainingNotification

logger = logging.getLogger(__name__)


def maintenance_context(request):
    if not request.user.is_authenticated:
        return {}
    try:
        current = get_current_window()
        upcoming = get_upcoming_window()
        notifications = MaintenanceNotification.objects.filter(
            recipient=request.user,
        ).select_related('window')[:10]
        unread_count = MaintenanceNotification.objects.filter(
            recipient=request.user, read_at__isnull=True,
        ).count()
        context = {
            'maintenance_current_window': current,
            'maintenance_upcoming_window': upcoming,
            'maintenance_notifications': notifications,
            'maintenance_unread_count': unread_count,
            'training_notifications': (),
            'training_unread_count': 0,
            'all_notifications_unread_count': unread_count,
            'maintenance_site_timezone': timezone.get_current_timezone_name(),
        }
        try:
            training_notifications = TrainingNotification.objects.filter(
                recipient=request.user,
            ).select_related('schedule__lab')[:10]
            training_unread_count = TrainingNotification.objects.filter(
                recipient=request.user, read_at__isnull=True,
            ).count()
            context.update({
                'training_notifications': training_notifications,
                'training_unread_count': training_unread_count,
                'all_notifications_unread_count': unread_count + training_unread_count,
            })
        except Exception:
            logger.exception('Could not load training notifications.')
        return context
    except Exception:
        logger.exception('Could not load maintenance notice context.')
        return {}
