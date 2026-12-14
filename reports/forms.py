from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from game.models import Organization, OrganizationMembership, Team, TeamMembership
from learn.models import EmailLab


class ReportFilterForm(forms.Form):
    DATE_RANGE_CHOICES = (
        ('7', 'Last 7 days'),
        ('30', 'Last 30 days'),
        ('90', 'Last 90 days'),
        ('custom', 'Custom range'),
    )
    DIFFICULTY_CHOICES = (
        ('all', 'All'),
        *EmailLab.Difficulty.choices,
        ('random', 'Random'),
    )

    date_range = forms.ChoiceField(
        choices=DATE_RANGE_CHOICES,
        initial='30',
        label='Date range',
    )
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='From',
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='To',
    )
    difficulty = forms.ChoiceField(
        choices=DIFFICULTY_CHOICES,
        initial='all',
        label='Difficulty',
    )
    team = forms.ModelChoiceField(
        queryset=Team.objects.none(),
        required=False,
        empty_label='All teams',
        label='Team or group',
    )
    organization = forms.ModelChoiceField(
        queryset=Organization.objects.none(),
        required=False,
        empty_label='All organizations',
        label='Organization',
    )
    activity_user = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        required=False,
        empty_label='All learners',
        label='Learner',
    )

    def __init__(
        self,
        *args,
        user,
        accessible_organizations,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        if user.is_superuser:
            organization_field = self.fields['organization']
            organization_field.queryset = accessible_organizations
            selected_id = (
                self.data.get('organization')
                if self.is_bound
                else self.initial.get('organization')
            )
            selected_organization = (
                accessible_organizations.filter(pk=selected_id).first()
                if selected_id
                else None
            )
            team_organizations = (
                accessible_organizations.filter(pk=selected_organization.pk)
                if selected_organization
                else accessible_organizations
            )
        else:
            self.fields.pop('organization')
            team_organizations = accessible_organizations

        self.fields['team'].queryset = Team.objects.filter(
            organization__in=team_organizations,
        ).order_by('name')
        learner_memberships = OrganizationMembership.objects.filter(
            organization__in=team_organizations,
            role=OrganizationMembership.Role.PARTICIPANT,
            is_active=True,
        )
        team_id = self.data.get('team') if self.is_bound else self.initial.get('team')
        if team_id and self.fields['team'].queryset.filter(pk=team_id).exists():
            learner_memberships = learner_memberships.filter(
                team_assignments__team_id=team_id,
            )
        self.fields['activity_user'].queryset = get_user_model().objects.filter(
            pk__in=learner_memberships.values('user_id'),
        ).order_by('first_name', 'last_name', 'username').distinct()

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('date_range') == 'custom':
            date_from = cleaned_data.get('date_from')
            date_to = cleaned_data.get('date_to')
            if not date_from:
                self.add_error('date_from', 'Choose a start date.')
            if not date_to:
                self.add_error('date_to', 'Choose an end date.')
            if date_from and date_to and date_from > date_to:
                self.add_error('date_to', 'End date must be on or after the start date.')
            if date_to and date_to > timezone.localdate():
                self.add_error('date_to', 'End date cannot be in the future.')
        return cleaned_data

    @property
    def is_custom_range(self):
        return self.data.get('date_range') == 'custom' if self.is_bound else False
