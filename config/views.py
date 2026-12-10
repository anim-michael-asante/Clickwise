from django.conf import settings
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import render
from django.urls import get_resolver, is_valid_path


def branded_not_found(request, **kwargs):
    if settings.APPEND_SLASH and not request.path_info.endswith('/'):
        # Exclude this fallback so only declared routes trigger APPEND_SLASH.
        real_patterns = tuple(get_resolver().url_patterns[:-1])
        slash_path = f'{request.path_info}/'
        match = is_valid_path(slash_path, urlconf=real_patterns)
        if match:
            unsafe_methods = {'POST', 'PUT', 'PATCH', 'DELETE'}
            if settings.DEBUG and request.method in unsafe_methods:
                raise RuntimeError(
                    'Django cannot redirect this request to a URL with a trailing '
                    'slash without losing submitted data.'
                )
            return HttpResponsePermanentRedirect(
                request.get_full_path(force_append_slash=True)
            )
    return render(request, '404.html', status=404)
