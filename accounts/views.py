import hashlib
import hmac

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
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
from django.views.generic.edit import FormView

from .forms import SignUpForm, UsernameAuthenticationForm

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
                user = form.save()
        except IntegrityError:
            if User._default_manager.filter(
                username__iexact=form.cleaned_data['username']
            ).exists():
                form.add_error('username', 'That username is already taken.')
                return self.form_invalid(form)
            raise

        login(
            self.request,
            user,
            backend='django.contrib.auth.backends.ModelBackend',
        )
        return redirect('home')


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
