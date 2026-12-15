from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class MaintenanceLock(models.Model):
    """Singleton row used to serialize window changes across workers."""

    singleton_id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)


class MaintenanceWindow(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        ACTIVE = 'active', 'Active'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    title = models.CharField(max_length=160)
    message = models.TextField(max_length=2000)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.SCHEDULED,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='created_maintenance_windows',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='cancelled_maintenance_windows',
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    ended_early_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-start_at', '-pk')
        indexes = [
            models.Index(fields=('status', 'start_at'), name='maint_status_start_idx'),
            models.Index(fields=('end_at', 'status'), name='maint_end_status_idx'),
        ]

    def clean(self):
        errors = {}
        if self.start_at and not timezone.is_aware(self.start_at):
            errors['start_at'] = 'Use a timezone-aware start time.'
        if self.end_at and not timezone.is_aware(self.end_at):
            errors['end_at'] = 'Use a timezone-aware end time.'
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            errors['end_at'] = 'End time must be after start time.'
        if errors:
            raise ValidationError(errors)

        if not self.start_at or self.status in {self.Status.CANCELLED, self.Status.COMPLETED}:
            return

        new_end = self.effective_end
        existing_windows = MaintenanceWindow.objects.exclude(
            status__in=(self.Status.CANCELLED, self.Status.COMPLETED),
        )
        if self.pk:
            existing_windows = existing_windows.exclude(pk=self.pk)
        for other in existing_windows.only('title', 'start_at', 'end_at', 'ended_early_at'):
            other_end = other.effective_end
            starts_before_other_ends = other_end is None or self.start_at < other_end
            other_starts_before_new_ends = new_end is None or other.start_at < new_end
            if starts_before_other_ends and other_starts_before_new_ends:
                raise ValidationError({
                    'start_at': f'This time overlaps maintenance window “{other.title}”.',
                })

    @property
    def effective_end(self):
        values = [value for value in (self.end_at, self.ended_early_at) if value is not None]
        return min(values) if values else None

    def __str__(self):
        return self.title


class MaintenanceAuditEvent(models.Model):
    class Action(models.TextChoices):
        CREATED = 'created', 'Created'
        EDITED = 'edited', 'Edited'
        CANCELLED = 'cancelled', 'Cancelled'
        ENDED_EARLY = 'ended_early', 'Ended early'
        STARTED = 'started', 'Started'
        COMPLETED = 'completed', 'Completed'
        IMPORTED = 'imported', 'Imported legacy state'

    window = models.ForeignKey(
        MaintenanceWindow,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='audit_events',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='maintenance_audit_events',
    )
    action = models.CharField(max_length=16, choices=Action.choices, db_index=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ('-occurred_at', '-pk')


class MaintenanceNotification(models.Model):
    class Event(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        STARTED = 'started', 'Started'
        ENDED = 'ended', 'Ended'
        CANCELLED = 'cancelled', 'Cancelled'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='maintenance_notifications',
    )
    window = models.ForeignKey(
        MaintenanceWindow,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    event = models.CharField(max_length=12, choices=Event.choices)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=('recipient', 'window', 'event'),
                name='maint_notification_once',
            ),
        ]
        indexes = [
            models.Index(fields=('recipient', 'read_at', 'created_at'), name='maint_notice_user_read_idx'),
        ]
