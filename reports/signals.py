from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from game.models import OrganizationMembership, ScenarioAttempt, TrainingRound
from learn.models import LabAttempt, LabFlagOutcome

from .services import invalidate_reports_cache


@receiver(post_save, sender=LabAttempt, dispatch_uid='reports.invalidate_lab_attempt_cache')
def invalidate_kpi_cache_after_attempt_save(sender, instance, **kwargs):
    organization_ids = set()
    if instance.organization_id is not None:
        organization_ids.add(instance.organization_id)
    if instance.status == LabAttempt.Status.IN_PROGRESS:
        organization_ids.update(
            OrganizationMembership.objects.filter(
                user_id=instance.user_id,
                role=OrganizationMembership.Role.PARTICIPANT,
                is_active=True,
            ).values_list('organization_id', flat=True)
        )
    for organization_id in organization_ids:
        transaction.on_commit(
            lambda organization_id=organization_id: invalidate_reports_cache(organization_id),
        )


@receiver(post_save, sender=LabFlagOutcome, dispatch_uid='reports.invalidate_lab_flag_cache')
def invalidate_missed_flags_cache_after_outcome_save(sender, instance, **kwargs):
    organization_id = instance.attempt.organization_id
    if organization_id is not None:
        transaction.on_commit(
            lambda: invalidate_reports_cache(organization_id),
        )


@receiver(post_save, sender=ScenarioAttempt, dispatch_uid='reports.invalidate_scenario_attempt_cache')
def invalidate_reports_after_scenario_attempt_save(sender, instance, **kwargs):
    organization_id = instance.training_round.membership.organization_id
    transaction.on_commit(
        lambda: invalidate_reports_cache(organization_id),
    )


@receiver(post_save, sender=TrainingRound, dispatch_uid='reports.invalidate_training_round_cache')
def invalidate_reports_after_training_round_save(sender, instance, **kwargs):
    organization_id = instance.membership.organization_id
    transaction.on_commit(
        lambda: invalidate_reports_cache(organization_id),
    )
