from django.urls import reverse

from .models import TourProgress
from .tour_config import TOUR_VERSION, tour_steps


def onboarding_tour(request):
    user = request.user
    if not user.is_authenticated:
        return {}
    try:
        progress = user.tour_progress
    except TourProgress.DoesNotExist:
        return {}

    version_changed = progress.tour_version != TOUR_VERSION
    active = version_changed or progress.status in {
        TourProgress.Status.NOT_STARTED,
        TourProgress.Status.IN_PROGRESS,
    }
    if not active:
        return {}

    has_team = False
    if not user.is_staff:
        from game.models import OrganizationMembership, TeamMembership
        membership = OrganizationMembership.objects.filter(
            user=user,
            is_active=True,
            role=OrganizationMembership.Role.PARTICIPANT,
        ).order_by('joined_at').first()
        has_team = bool(membership and TeamMembership.objects.filter(membership=membership).exists())

    steps = tour_steps(user, has_team=has_team)
    if not steps:
        return {}
    current_step = 0 if version_changed else min(progress.current_step, len(steps) - 1)
    if not version_changed and current_step != progress.current_step:
        progress.current_step = current_step
        progress.save(update_fields=('current_step', 'updated_at'))
    steps[-1]['cta_url'] = (
        reverse('game:dashboard') if user.is_staff
        else f"{reverse('learn:random-lab')}?difficulty=easy"
    ) if steps[-1].get('kind') == 'finish' else steps[-1].get('cta_url')

    page_urls = {
        'home': reverse('game:player-home'),
        'learn': reverse('learn:paths'),
        'play': reverse('game:player-play-page'),
        'league': reverse('game:player-league-page'),
        'dashboard': reverse('game:dashboard'),
    }
    payload = {
        'version': TOUR_VERSION,
        'status': TourProgress.Status.NOT_STARTED if version_changed else progress.status,
        'step': current_step,
        'steps': steps,
        'pageUrls': page_urls,
        'endpoint': reverse('tour-update'),
        'firstName': user.first_name.strip() or user.get_username(),
    }
    return {'tour_payload': payload, 'tour_bootstrap': True}
