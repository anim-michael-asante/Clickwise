from functools import wraps

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from game.views import player_context

from .models import LearningModule, LearningPath


def _participant_page(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect('game:dashboard')
        return view(request, *args, **kwargs)
    return wrapped


def _learning_context(request, active_tab):
    participant = player_context(request)
    return {
        'participant_points': participant['points'],
        'participant_streak': participant['streak'],
        'active_nav': 'learn',
        'active_learn_tab': active_tab,
    }


@_participant_page
def paths(request):
    published_paths = list(
        LearningPath.objects.filter(is_published=True)
        .annotate(lessons=Count('modules', filter=Q(modules__is_published=True)))
        .order_by('display_order', 'title')
    )
    path_data = [
        {
            'title': item.title,
            'slug': item.slug,
            'description': item.description,
            'category': item.category,
            'difficulty': item.get_difficulty_display(),
            'status': 'not-started',
            'progress': None,
        }
        for item in published_paths
    ]
    context = _learning_context(request, 'paths')
    context.update({
        'paths': published_paths,
        'path_browser_data': path_data,
        'learning_path_count': len(published_paths),
        'continue_path': None,
        'has_progress': False,
        'page_title': 'Learn to Spot Phishing',
    })
    return render(request, 'learn/paths.html', context)


@_participant_page
def modules(request):
    available_modules = LearningModule.objects.filter(
        is_published=True, path__is_published=True,
    ).select_related('path').order_by('path__display_order', 'path__title', 'display_order', 'title')
    context = _learning_context(request, 'modules')
    context.update({
        'modules': available_modules,
        'module_count': available_modules.count(),
        'page_title': 'Learning modules',
    })
    return render(request, 'learn/modules.html', context)


@_participant_page
def path_detail(request, slug):
    path = get_object_or_404(LearningPath, slug=slug, is_published=True)
    lessons = path.modules.filter(is_published=True)
    context = _learning_context(request, 'paths')
    context.update({
        'learning_path': path,
        'modules': lessons,
        'page_title': path.title,
    })
    return render(request, 'learn/path_detail.html', context)


@_participant_page
def module_detail(request, path_slug, module_slug):
    module = get_object_or_404(
        LearningModule.objects.select_related('path'),
        path__slug=path_slug,
        path__is_published=True,
        slug=module_slug,
        is_published=True,
    )
    context = _learning_context(request, 'modules')
    context.update({'module': module, 'page_title': module.title})
    return render(request, 'learn/module_detail.html', context)


@_participant_page
def coming_soon(request, section='learning'):
    if section == 'modules':
        return redirect('learn:modules')
    context = _learning_context(request, '')
    context.update({
        'section_title': section.replace('-', ' ').title(),
        'page_title': 'Coming soon',
    })
    return render(request, 'learn/coming_soon.html', context)
