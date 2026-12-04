from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render
from django.utils import timezone

from .mock import MISSED_FLAGS, RECENTLY_ACTIVE, SCENARIOS, SECTION_DETAILS, STATS, participation_series


def staff_required(view):
    return login_required(
        user_passes_test(lambda user: user.is_staff, raise_exception=True)(view)
    )


def _display_name(user):
    return user.get_full_name().strip() or user.get_username()


def _greeting():
    hour = timezone.localtime().hour
    if hour < 12:
        return 'Good morning'
    if hour < 18:
        return 'Good afternoon'
    return 'Good evening'


@staff_required
def dashboard(request):
    return render(request, 'game/dashboard.html', {
        'active_section': 'dashboard',
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
        'stats': STATS,
        'scenarios': SCENARIOS,
        'recently_active': RECENTLY_ACTIVE,
        'missed_flags': MISSED_FLAGS,
        'participation_data': participation_series(),
    })


@staff_required
def section(request, slug):
    title, description = SECTION_DETAILS.get(slug, ('Coming soon', 'This Clickwise section is not available yet.'))
    return render(request, 'game/section.html', {
        'active_section': slug,
        'section_title': title,
        'section_description': description,
        'display_name': _display_name(request.user),
        'greeting': _greeting(),
    })
