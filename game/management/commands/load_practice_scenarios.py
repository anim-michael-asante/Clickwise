import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from game.models import (
    Organization,
    RedFlag,
    Scenario,
    ScenarioCategory,
    ScenarioRedFlag,
)


class Command(BaseCommand):
    help = 'Load the five fictional practice scenarios into an organization.'

    def add_arguments(self, parser):
        parser.add_argument('organization_id', type=int)

    def handle(self, *args, **options):
        try:
            organization = Organization.objects.get(pk=options['organization_id'])
        except Organization.DoesNotExist as exc:
            raise CommandError('Choose an existing workspace organization ID.') from exc

        fixture_path = Path(__file__).resolve().parents[2] / 'fixtures' / 'practice_scenarios.json'
        scenarios = json.loads(fixture_path.read_text(encoding='utf-8'))
        created_count = 0

        for scenario_data in scenarios:
            red_flags = scenario_data.pop('red_flags')
            category_name = scenario_data.pop('category')
            category, _ = ScenarioCategory.objects.get_or_create(
                organization=organization,
                name=category_name,
            )
            scenario, created = Scenario.objects.get_or_create(
                organization=organization,
                title=scenario_data['title'],
                defaults={
                    **scenario_data,
                    'category': category,
                    'status': Scenario.Status.LIVE,
                },
            )
            created_count += int(created)

            for code, label, description in red_flags:
                red_flag, _ = RedFlag.objects.get_or_create(
                    code=code,
                    defaults={'label': label, 'description': description},
                )
                ScenarioRedFlag.objects.get_or_create(
                    scenario=scenario,
                    red_flag=red_flag,
                )

        self.stdout.write(self.style.SUCCESS(
            f'Loaded {created_count} new practice scenarios for {organization.name}.'
        ))
