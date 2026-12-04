from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from disposable_email import is_disposable

from .models import UserProfile

User = get_user_model()


class SignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, label='First name')
    middle_name = forms.CharField(
        max_length=150,
        label='Middle name (optional)',
        required=False,
    )
    last_name = forms.CharField(max_length=150, label='Last name')
    username = forms.RegexField(
        regex=r'^[A-Za-z0-9][A-Za-z0-9._-]{2,29}$',
        min_length=3,
        max_length=30,
        error_messages={
            'invalid': (
                'Use 3–30 letters, numbers, periods, underscores, or hyphens; '
                'start with a letter or number.'
            ),
        },
        help_text='Usernames are case-insensitive and must be unique.',
    )
    email = forms.EmailField(max_length=254)

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields((
            'first_name',
            'middle_name',
            'last_name',
            'username',
            'email',
            'password1',
            'password2',
        ))

    def clean_first_name(self):
        value = self.cleaned_data['first_name'].strip()
        if not value:
            raise forms.ValidationError('Enter your first name.')
        return value

    def clean_middle_name(self):
        return self.cleaned_data['middle_name'].strip()

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if is_disposable(email):
            raise forms.ValidationError(
                'Use a permanent email address. Temporary email addresses are not accepted.'
            )
        return email

    def clean_last_name(self):
        value = self.cleaned_data['last_name'].strip()
        if not value:
            raise forms.ValidationError('Enter your last name.')
        return value

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if not username:
            return username

        username = username.strip().lower()
        if User._default_manager.filter(username__iexact=username).exists():
            raise forms.ValidationError('That username is already taken.')
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            user.save()
            UserProfile.objects.create(
                user=user,
                middle_name=self.cleaned_data['middle_name'],
            )
            self.save_m2m()
        return user


class UsernameAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Username or email'
        self.fields['username'].widget.attrs.update({
            'autocomplete': 'username',
            'placeholder': 'Your username or email address',
            'aria-describedby': 'id_username-error',
        })
        self.fields['password'].widget.attrs.update({
            'autocomplete': 'current-password',
            'placeholder': 'Enter your password',
            'aria-describedby': 'id_password-error',
        })
        if self.is_bound:
            for name in ('username', 'password'):
                self.fields[name].widget.attrs['aria-invalid'] = str(
                    bool(self.errors.get(name))
                ).lower()

    def clean(self):
        username = self.cleaned_data.get('username')
        if username:
            identifier = username.strip()
            username_matches = list(
                User._default_manager
                .filter(username__iexact=identifier)
                .values_list('username', flat=True)[:2]
            )
            if len(username_matches) == 1:
                identifier = username_matches[0]
            elif not username_matches:
                email_matches = list(
                    User._default_manager
                    .filter(email__iexact=identifier)
                    .values_list('username', flat=True)[:2]
                )
                if len(email_matches) == 1:
                    identifier = email_matches[0]
            self.cleaned_data['username'] = identifier
        return super().clean()
