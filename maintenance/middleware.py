import logging

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import Resolver404, resolve
from django.utils import timezone

from .services import get_current_window

logger = logging.getLogger(__name__)


class MaintenanceModeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._exempt(request):
            return self.get_response(request)
        try:
            window = get_current_window()
        except Exception:
            logger.exception('Maintenance state lookup failed; allowing request.')
            return self.get_response(request)
        if not window or (request.user.is_authenticated and request.user.is_superuser):
            return self.get_response(request)

        retry = 300
        if window.get('end_at'):
            retry = max(1, int((window['end_at'] - timezone.now()).total_seconds()))
        if 'application/json' in request.headers.get('Accept', ''):
            response = JsonResponse({'detail': window['message'], 'maintenance': window}, status=503)
        elif request.headers.get('HX-Request'):
            response = render(request, 'maintenance/notice.html', {'maintenance_window': window}, status=503)
            response['HX-Retarget'] = '#maintenance-live-notice'
            response['HX-Reswap'] = 'innerHTML'
        else:
            response = render(request, 'maintenance/page.html', {
                'maintenance_window': window,
                'maintenance_site_timezone': timezone.get_current_timezone_name(),
            }, status=503)
        response['Retry-After'] = str(retry)
        response['Cache-Control'] = 'no-store'
        return response

    @staticmethod
    def _exempt(request):
        path = request.path_info
        media_url = getattr(settings, 'MEDIA_URL', None)
        if path.startswith(settings.STATIC_URL) or (media_url and media_url != '/' and path.startswith(media_url)):
            return True
        try:
            match = resolve(path)
        except Resolver404:
            return path.startswith('/admin/') or path.startswith('/maintenance/')
        return (
            match.namespace == 'admin'
            or match.url_name in {'login', 'logout', 'health', 'maintenance-control', 'maintenance-status', 'maintenance-notifications-read'}
            or match.namespace == 'maintenance'
        )
