import hashlib
import hmac

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic.edit import FormView

from .forms import SignUpForm, UsernameAuthenticationForm
from .models import TourProgress
from .tour_config import TOUR_VERSION, tour_steps

User = get_user_model()


class ClickwiseLogoutView(LogoutView):
    def post(self, request, *args, **kwargs):
        timed_out = request.POST.get('session_timeout') == '1'
        response = super().post(request, *args, **kwargs)
        if timed_out:
            messages.info(
                request,
                'You were signed out after a period of inactivity. Please sign in again.',
            )
        return response


class SignUpView(FormView):
    template_name = 'auth/signup.html'
    form_class = SignUpForm
    rate_limit = 5
    rate_window_seconds = 60 * 60

    def dispatch(self, request, *args, **kwargs):
        if request.method == 'POST' and self._rate_limited(request):
            return HttpResponse(
                'Too many sign-up attempts. Please try again later.',
                status=429,
                headers={'Retry-After': str(self.rate_window_seconds)},
            )
        return super().dispatch(request, *args, **kwargs)

    def _rate_limited(self, request):
        # Only use REMOTE_ADDR. X-Forwarded-For is untrusted unless a proxy
        # explicitly strips and replaces it before the request reaches Django.
        remote_addr = request.META.get('REMOTE_ADDR', '')
        identity = hmac.new(
            settings.SECRET_KEY.encode(),
            remote_addr.encode(),
            hashlib.sha256,
        ).hexdigest()
        cache_key = f'clickwise:signup:{identity}'
        try:
            if cache.add(cache_key, 1, timeout=self.rate_window_seconds):
                return False
            try:
                attempts = cache.incr(cache_key)
            except ValueError:
                # The counter may expire between add() and incr().
                if cache.add(cache_key, 1, timeout=self.rate_window_seconds):
                    return False
                attempts = cache.incr(cache_key)
        except Exception:
            # Fail closed if the configured rate-limit store is unavailable.
            return True
        return attempts > self.rate_limit

    def form_valid(self, form):
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            if User._default_manager.filter(
                username__iexact=form.cleaned_data['username']
            ).exists():
                return self._generic_signup_response()
            raise

        return self._generic_signup_response()

    def form_invalid(self, form):
        if 'username' in form.errors:
            return self._generic_signup_response()
        return super().form_invalid(form)

    def _generic_signup_response(self):
        messages.info(
            self.request,
            'If your sign-up details were accepted, you can sign in now.',
        )
        return redirect('signup')


class ClickwiseLoginView(LoginView):
    template_name = 'auth/login.html'
    form_class = UsernameAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        if self.request.user.is_staff:
            return reverse('game:dashboard')
        return super().get_success_url()

    def form_valid(self, form):
        response = super().form_valid(form)
        max_age = 60 * 60 * 24 * 30 if self.request.POST.get('remember_me') else 0
        self.request.session.set_expiry(max_age)
        return response


class ClickwisePasswordResetView(PasswordResetView):
    template_name = 'auth/password_reset.html'
    email_template_name = 'auth/password_reset_email.txt'
    subject_template_name = 'auth/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')
    rate_limit = 10
    rate_window_seconds = 60 * 60

    def dispatch(self, request, *args, **kwargs):
        if request.method == 'POST' and self._rate_limited(request):
            return HttpResponse(
                'Too many password reset requests. Please try again later.',
                status=429,
                headers={'Retry-After': str(self.rate_window_seconds)},
            )
        return super().dispatch(request, *args, **kwargs)

    def _rate_limited(self, request):
        remote_addr = request.META.get('REMOTE_ADDR', '')
        identity = hmac.new(
            settings.SECRET_KEY.encode(),
            remote_addr.encode(),
            hashlib.sha256,
        ).hexdigest()
        cache_key = f'clickwise:password-reset:{identity}'
        try:
            if cache.add(cache_key, 1, timeout=self.rate_window_seconds):
                return False
            try:
                attempts = cache.incr(cache_key)
            except ValueError:
                if cache.add(cache_key, 1, timeout=self.rate_window_seconds):
                    return False
                attempts = cache.incr(cache_key)
        except Exception:
            return True
        return attempts > self.rate_limit


class ClickwisePasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'auth/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields['new_password1'].widget.attrs['autocomplete'] = 'new-password'
        form.fields['new_password2'].widget.attrs['autocomplete'] = 'new-password'
        return form


def home(request):
    if not request.user.is_authenticated:
        return redirect('signup')
    if request.user.is_staff:
        return redirect('game:dashboard')
    from game.views import player_home
    return player_home(request)


def _tour_steps_for_user(user):
    has_team = False
    if not user.is_staff:
        from game.models import OrganizationMembership, TeamMembership
        membership = OrganizationMembership.objects.filter(
            user=user,
            is_active=True,
            role=OrganizationMembership.Role.PARTICIPANT,
        ).order_by('joined_at').first()
        has_team = bool(membership and TeamMembership.objects.filter(membership=membership).exists())
    return tour_steps(user, has_team=has_team)


def _tour_rate_limited(user):
    key = f'clickwise:tour-update:{user.pk}'
    try:
        if cache.add(key, 1, timeout=60):
            return False
        try:
            attempts = cache.incr(key)
        except ValueError:
            if cache.add(key, 1, timeout=60):
                return False
            attempts = cache.incr(key)
    except Exception:
        return True
    return attempts > 60


def tour_update(request):
    if not request.user.is_authenticated:
        from django.contrib.auth.views import redirect_to_login
        return redirect_to_login(request.get_full_path())
    if request.method != 'POST':
        return HttpResponse('Method not allowed.', status=405)
    if request.headers.get('HX-Request') != 'true':
        return HttpResponse('This endpoint accepts tour updates only.', status=400)
    if _tour_rate_limited(request.user):
        return HttpResponse('Please wait a moment before continuing.', status=429)

    steps = _tour_steps_for_user(request.user)
    version = request.POST.get('version', '')
    action = request.POST.get('action', '')
    raw_step = request.POST.get('step', '')
    raw_from_step = request.POST.get('from_step', '')
    try:
        requested_step = int(raw_step) if raw_step else None
    except (TypeError, ValueError):
        requested_step = None
    try:
        expected_step = int(raw_from_step) if raw_from_step else None
    except (TypeError, ValueError):
        expected_step = None

    with transaction.atomic():
        progress, _ = TourProgress.objects.select_for_update().get_or_create(
            user=request.user,
            defaults={'tour_version': TOUR_VERSION},
        )
        if version != TOUR_VERSION:
            return render(request, 'accounts/partials/tour_state.html', {
                'tour_error': 'This tour has changed. Refresh the page to continue.',
            }, status=409)
        if progress.tour_version != TOUR_VERSION:
            progress.tour_version = TOUR_VERSION
            progress.status = TourProgress.Status.NOT_STARTED
            progress.current_step = 0
            progress.completed_at = None

        if action not in {'skip', 'dismiss', 'replay'} and expected_step != progress.current_step:
            return render(request, 'accounts/partials/tour_state.html', {
                'tour_error': 'The tour moved in another tab. Refresh to continue from the saved step.',
            }, status=409)

        if action == 'start':
            if progress.status not in {TourProgress.Status.NOT_STARTED, TourProgress.Status.IN_PROGRESS}:
                return render(request, 'accounts/partials/tour_state.html', {'tour_error': 'Replay the tour to start again.'}, status=409)
            if requested_step != (1 if len(steps) > 1 else 0) or progress.current_step not in {0, 1}:
                return render(request, 'accounts/partials/tour_state.html', {'tour_error': 'That tour step is unavailable.'}, status=400)
            progress.status = TourProgress.Status.IN_PROGRESS
            progress.current_step = 1 if len(steps) > 1 else 0
        elif action == 'replay':
            progress.status = TourProgress.Status.IN_PROGRESS
            progress.current_step = 0
            progress.completed_at = None
        elif action in {'skip', 'dismiss'}:
            progress.status = TourProgress.Status.SKIPPED
        elif action == 'progress':
            if progress.status != TourProgress.Status.IN_PROGRESS or requested_step is None:
                return render(request, 'accounts/partials/tour_state.html', {'tour_error': 'That tour step is unavailable.'}, status=400)
            if not 0 <= requested_step < len(steps) or abs(requested_step - progress.current_step) > 1:
                return render(request, 'accounts/partials/tour_state.html', {'tour_error': 'That tour step is unavailable.'}, status=400)
            progress.current_step = requested_step
        elif action == 'complete':
            if (
                progress.status != TourProgress.Status.IN_PROGRESS
                or requested_step != progress.current_step
                or progress.current_step != len(steps) - 1
            ):
                return render(request, 'accounts/partials/tour_state.html', {'tour_error': 'Finish the last tour step first.'}, status=400)
            progress.status = TourProgress.Status.COMPLETED
            progress.completed_at = timezone.now()
        else:
            return render(request, 'accounts/partials/tour_state.html', {'tour_error': 'That tour action is unavailable.'}, status=400)

        progress.save()

    return render(request, 'accounts/partials/tour_state.html', {
        'tour_status': progress.status,
        'tour_step': progress.current_step,
        'tour_version': progress.tour_version,
    })


def tour_replay(request):
    if not request.user.is_authenticated:
        from django.contrib.auth.views import redirect_to_login
        return redirect_to_login(request.get_full_path())
    if request.method != 'POST':
        return HttpResponse('Method not allowed.', status=405)
    if _tour_rate_limited(request.user):
        return HttpResponse('Please wait a moment before replaying the tour.', status=429)
    progress, _ = TourProgress.objects.get_or_create(
        user=request.user,
        defaults={'tour_version': TOUR_VERSION},
    )
    progress.tour_version = TOUR_VERSION
    progress.status = TourProgress.Status.IN_PROGRESS
    progress.current_step = 0
    progress.completed_at = None
    progress.save(update_fields=('tour_version', 'status', 'current_step', 'completed_at', 'updated_at'))
    return redirect('home')
