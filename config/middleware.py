import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect, render

from game.models import SiteConfiguration


class PermissionsPolicyMiddleware:
    """Disable browser features that this application does not use."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault(
            'Permissions-Policy',
            'camera=(), microphone=(), geolocation=(), payment=()',
        )
        return response


class PlayerMaintenanceModeMiddleware:
    """Pause participant access globally while leaving staff operations available."""

    exempt_paths = ('/static/', '/media/', '/login/', '/logout/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(self.exempt_paths) or request.user.is_staff:
            return self.get_response(request)
        maintenance_active = SiteConfiguration.objects.filter(
            singleton_id=1,
        ).values_list('maintenance_mode', flat=True).first()
        if maintenance_active:
            response = render(
                request, 'maintenance.html',
                {'retry_url': request.get_full_path()}, status=503,
            )
            response['Retry-After'] = '300'
            response['Cache-Control'] = 'no-store'
            return response
        return self.get_response(request)


class IdleSessionTimeoutMiddleware:
    """End authenticated sessions after a period without a request."""

    session_key = '_clickwise_last_activity'
    message = 'You were signed out after a period of inactivity. Please sign in again.'

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            now = time.time()
            timeout = settings.SESSION_IDLE_TIMEOUT_SECONDS
            last_activity = request.session.get(self.session_key)

            try:
                expired = (
                    last_activity is not None
                    and now - float(last_activity) >= timeout
                )
            except (TypeError, ValueError):
                expired = False

            if expired:
                logout(request)
                messages.info(request, self.message)
                return redirect('login')

            request.session[self.session_key] = now

        return self.get_response(request)
