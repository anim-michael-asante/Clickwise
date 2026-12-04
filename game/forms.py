from django import forms

from .models import Team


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
