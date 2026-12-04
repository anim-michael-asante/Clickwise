from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.generic.edit import FormView

from .forms import SignUpForm, UsernameAuthenticationForm

User = get_user_model()


class SignUpView(FormView):
    template_name = 'auth/signup.html'
    form_class = SignUpForm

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

    def form_valid(self, form):
        response = super().form_valid(form)
        max_age = 60 * 60 * 24 * 30 if self.request.POST.get('remember_me') else 0
        self.request.session.set_expiry(max_age)
        return response


def home(request):
    if not request.user.is_authenticated:
        return redirect('signup')
    return render(request, 'auth/home.html')
