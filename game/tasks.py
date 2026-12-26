from django.utils import timezone

from .models import (
    OrganizationMembership,
    TrainingNotification,
    TrainingSchedule,
)


def dispatch_training_notifications(schedule_id):
    """Idempotently synchronize notifications for a scheduled training."""
    schedule = TrainingSchedule.objects.select_related('lab').get(pk=schedule_id)
    current_time = timezone.now()
    notifications = TrainingNotification.objects.filter(schedule=schedule)

    if schedule.status != TrainingSchedule.Status.SCHEDULED:
        notifications.update(
            title='Training cancelled',
            cancelled_at=current_time,
        )
        return 0

    memberships = OrganizationMembership.objects.filter(
        scheduled_training_assignments__schedule=schedule,
        organization=schedule.organization,
        role=OrganizationMembership.Role.PARTICIPANT,
        is_active=True,
        user__is_active=True,
        user__is_staff=False,
        user__is_superuser=False,
    ).distinct()
    recipient_ids = list(memberships.values_list('user_id', flat=True))
    existing = set(notifications.filter(recipient_id__in=recipient_ids).values_list('recipient_id', flat=True))
    for recipient_id in recipient_ids:
        notice, created = TrainingNotification.objects.get_or_create(
            schedule=schedule,
            recipient_id=recipient_id,
            defaults={
                'title': 'Training scheduled',
                'training_name': schedule.lab.title,
                'scheduled_at': schedule.scheduled_at,
            },
        )
        if not created:
            TrainingNotification.objects.filter(pk=notice.pk).update(
                title='Training scheduled',
                training_name=schedule.lab.title,
                scheduled_at=schedule.scheduled_at,
                cancelled_at=None,
            )
    notifications.exclude(recipient_id__in=recipient_ids).update(
        title='Training assignment updated',
        cancelled_at=current_time,
    )
    return len(recipient_ids)
