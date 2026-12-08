from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render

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
    return render(request, 'learn/paths.html', {
        'paths': items,
        'learning_path_count': len(items),
        'participant_points': 120,
        'participant_streak': 4,
        'active_nav': 'learn',
        'active_learn_tab': 'paths',
        'page_title': 'Learn to Spot Phishing',
    })


@_participant_page
def coming_soon(request, section='learning'):
    return render(request, 'learn/coming_soon.html', {
        'section_title': section.replace('-', ' ').title(),
        'active_nav': 'learn',
        'participant_points': 120,
        'participant_streak': 4,
        'page_title': 'Coming soon',
    })


@_participant_page
def path_detail(request, slug):
    path = next((item for item in paths_for_page() if item['slug'] == slug), None)
    if path is None:
        raise Http404
    return render(request, 'learn/coming_soon.html', {
        'section_title': path['title'],
        'section_description': path['description'],
        'active_nav': 'learn',
        'participant_points': 120,
        'participant_streak': 4,
        'page_title': path['title'],
    })
