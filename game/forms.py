from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Q
from django.utils import timezone
from disposable_email import is_disposable

from accounts.models import UserProfile
from learn.models import EmailLab, OrganizationEmailLabVisibility

from .models import Organization, OrganizationMembership, Team, TeamMembership, TrainingSchedule

User = get_user_model()


class WorkspaceForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ('name',)
        widgets = {
            'name': forms.TextInput(attrs={
                'maxlength': 180,
                'autocomplete': 'organization',
            }),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Enter a workspace name.')
        return name


class DashboardParticipantForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    middle_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=254)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('first_name', 'last_name', 'username', 'email')

    def clean_first_name(self):
        value = self.cleaned_data['first_name'].strip()
        if not value:
            raise forms.ValidationError('Enter a first name.')
        return value

    def clean_last_name(self):
        value = self.cleaned_data['last_name'].strip()
        if not value:
            raise forms.ValidationError('Enter a last name.')
        return value

    def clean_middle_name(self):
        return self.cleaned_data['middle_name'].strip()

    def clean_username(self):
        username = self.cleaned_data['username'].strip().lower()
        if User._default_manager.filter(username__iexact=username).exists():
            raise forms.ValidationError('That username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if is_disposable(email):
            raise forms.ValidationError(
                'Use a permanent email address. Temporary email addresses are not accepted.'
            )
        if User._default_manager.filter(email__iexact=email).exists():
            raise forms.ValidationError('That email address is already in use.')
        return email


class ExistingUserChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, user):
        display_name = user.get_full_name().strip() or user.get_username()
        return f'{display_name} (@{user.get_username()})'


class ExistingParticipantForm(forms.Form):
    user = ExistingUserChoiceField(
        queryset=User._default_manager.none(),
        label='Unassigned account',
        empty_label='Choose an account',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        assigned_user_ids = OrganizationMembership.objects.values('user_id')
        self.fields['user'].queryset = (
            User._default_manager
            .filter(is_active=True, is_staff=False, is_superuser=False)
            .exclude(pk__in=assigned_user_ids)
            .order_by('username', 'pk')
        )


class ParticipantDetailsForm(forms.Form):
    first_name = forms.CharField(max_length=150, label='First name')
    middle_name = forms.CharField(max_length=150, required=False, label='Middle name')
    last_name = forms.CharField(max_length=150, label='Last name')
    email = forms.EmailField(max_length=254)
    teams = forms.ModelMultipleChoiceField(
        queryset=Team.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Groups',
    )

    def __init__(self, *args, user=None, membership=None, organization=None, **kwargs):
        self.membership = membership
        self.organization = organization
        super().__init__(*args, **kwargs)
        user = membership.user if membership is not None else user
        if user is None:
            raise ValueError('A user or organization membership is required.')
        self.user = user
        try:
            middle_name = user.profile.middle_name
        except UserProfile.DoesNotExist:
            middle_name = ''
        self.initial.setdefault('first_name', user.first_name)
        self.initial.setdefault('middle_name', middle_name)
        self.initial.setdefault('last_name', user.last_name)
        self.initial.setdefault('email', user.email)
        self.fields['teams'].queryset = (
            Team.objects.filter(organization=organization).order_by('name', 'pk')
            if organization is not None
            else Team.objects.none()
        )
        if not self.is_bound and membership is not None:
            self.initial['teams'] = Team.objects.filter(
                memberships__membership=membership,
            )

    def clean_first_name(self):
        value = self.cleaned_data['first_name'].strip()
        if not value:
            raise forms.ValidationError('Enter a first name.')
        return value

    def clean_middle_name(self):
        return self.cleaned_data['middle_name'].strip()

    def clean_last_name(self):
        value = self.cleaned_data['last_name'].strip()
        if not value:
            raise forms.ValidationError('Enter a last name.')
        return value

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        duplicate = User._default_manager.filter(email__iexact=email).exclude(
            pk=self.user.pk,
        )
        if duplicate.exists():
            raise forms.ValidationError('That email address is already in use.')
        return email

    def save(self):
        user = self.user
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.email = self.cleaned_data['email']
        user.save(update_fields=('first_name', 'last_name', 'email'))
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.middle_name = self.cleaned_data['middle_name']
        profile.save(update_fields=('middle_name',))

        if self.membership is not None:
            selected_team_ids = set(
                self.cleaned_data['teams'].values_list('pk', flat=True)
            )
            assignments = TeamMembership.objects.filter(membership=self.membership)
            assignments.exclude(team_id__in=selected_team_ids).delete()
            for team_id in selected_team_ids:
                TeamMembership.objects.get_or_create(
                    team_id=team_id,
                    membership=self.membership,
                )


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ('name',)
        widgets = {
            'name': forms.TextInput(attrs={
                'maxlength': 100,
                'autocomplete': 'organization',
            }),
        }

    def __init__(self, *args, organization, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        matching_teams = Team.objects.filter(
            organization=self.organization,
            name__iexact=name,
        )
        if self.instance.pk:
            matching_teams = matching_teams.exclude(pk=self.instance.pk)
        if matching_teams.exists():
            raise forms.ValidationError('A team with this name already exists.')
        return name


class TeamEditForm(TeamForm):
    league_hidden = forms.BooleanField(required=False)

    class Meta(TeamForm.Meta):
        fields = ('name', 'league_hidden')


class TeamJoinForm(forms.Form):
    join_code = forms.CharField(
        max_length=16,
        min_length=16,
        strip=True,
        widget=forms.TextInput(attrs={
            'autocomplete': 'one-time-code',
            'autocapitalize': 'characters',
            'spellcheck': 'false',
            'placeholder': '16-character team code',
        }),
        label='Team join code',
    )

    def clean_join_code(self):
        code = self.cleaned_data['join_code'].strip().upper()
        if not code.isalnum():
            raise forms.ValidationError('Enter the 16-character code from your team admin.')
        return code


class TrainingScheduleForm(forms.Form):
    lab = forms.ModelChoiceField(
        queryset=EmailLab.objects.none(),
        label='Training lab',
        empty_label='Choose a lab',
    )
    memberships = forms.ModelMultipleChoiceField(
        queryset=OrganizationMembership.objects.none(),
        label='Assign participants',
        widget=forms.CheckboxSelectMultiple,
    )
    scheduled_at = forms.DateTimeField(
        label='Scheduled date and time',
        input_formats=('%Y-%m-%dT%H:%M',),
        widget=forms.DateTimeInput(
            attrs={'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M',
        ),
    )

    def __init__(self, *args, organization, instance=None, **kwargs):
        self.organization = organization
        self.instance = instance
        super().__init__(*args, **kwargs)
        self.fields['lab'].queryset = (
            EmailLab.objects.filter(is_active=True)
            .filter(Q(organization__isnull=True) | Q(organization=organization))
            .exclude(
                organization_visibility__organization=organization,
                organization_visibility__is_hidden=True,
            )
            .order_by('title', 'pk')
            .distinct()
        )
        self.fields['memberships'].queryset = OrganizationMembership.objects.filter(
            organization=organization,
            role=OrganizationMembership.Role.PARTICIPANT,
            is_active=True,
            user__is_active=True,
            user__is_staff=False,
            user__is_superuser=False,
        ).select_related('user').order_by('user__first_name', 'user__last_name', 'user__username')
        if instance is not None and not self.is_bound:
            self.initial.setdefault('lab', instance.lab_id)
            self.initial.setdefault('scheduled_at', timezone.localtime(instance.scheduled_at))
            self.initial.setdefault(
                'memberships',
                instance.assignments.values_list('membership_id', flat=True),
            )

    def clean_scheduled_at(self):
        scheduled_at = self.cleaned_data['scheduled_at']
        if scheduled_at <= timezone.now():
            raise forms.ValidationError('Choose a future date and time.')
        return scheduled_at

    def save(self, *, user, instance=None):
        schedule = instance or TrainingSchedule(organization=self.organization)
        schedule.organization = self.organization
        schedule.lab = self.cleaned_data['lab']
        schedule.scheduled_at = self.cleaned_data['scheduled_at']
        schedule.created_by = schedule.created_by or user
        schedule.status = TrainingSchedule.Status.SCHEDULED
        schedule.full_clean()
        schedule.save()
        selected_membership_ids = set(
            self.cleaned_data['memberships'].values_list('pk', flat=True)
        )
        schedule.assignments.exclude(membership_id__in=selected_membership_ids).delete()
        for membership_id in selected_membership_ids:
            schedule.assignments.get_or_create(membership_id=membership_id)
        return schedule
