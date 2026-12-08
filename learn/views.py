from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render

from game.views import player_context

from .mock import paths_for_page


def _participant_page(view):
    @login_required
    def wrapped(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect('game:dashboard')
        return view(request, *args, **kwargs)
    return wrapped


@_participant_page
def paths(request):
    items = paths_for_page()
    in_progress = next((item for item in items if item['status'] == 'in-progress'), None)
    has_progress = any(item['progress'] is not None for item in items)
    participant = player_context(request)
    return render(request, 'learn/paths.html', {
        'paths': items,
        'learning_path_count': len(items),
        'continue_path': in_progress,
        'has_progress': has_progress,
        'participant_points': participant['points'],
        'participant_streak': participant['streak'],
        'active_nav': 'learn',
        'active_learn_tab': 'paths',
        'page_title': 'Learn to Spot Phishing',
    })


@_participant_page
def coming_soon(request, section='learning'):
    participant = player_context(request)
    return render(request, 'learn/coming_soon.html', {
        'section_title': section.replace('-', ' ').title(),
        'active_nav': 'learn',
        'participant_points': participant['points'],
        'participant_streak': participant['streak'],
        'page_title': 'Coming soon',
    })


@_participant_page
def path_detail(request, slug):
    path = next((item for item in paths_for_page() if item['slug'] == slug), None)
    if path is None:
        raise Http404
    participant = player_context(request)
    return render(request, 'learn/coming_soon.html', {
        'section_title': path['title'],
        'section_description': path['description'],
        'active_nav': 'learn',
        'participant_points': participant['points'],
        'participant_streak': participant['streak'],
        'page_title': path['title'],
    })
