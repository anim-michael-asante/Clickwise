from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Plan(models.Model):
    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=80)
    seat_limit = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class Organization(models.Model):
    name = models.CharField(max_length=180)
    plan = models.ForeignKey(
        Plan,
        on_delete=models.PROTECT,
        related_name='organizations',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='created_organizations',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class OrganizationMembership(models.Model):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Admin'
        PARTICIPANT = 'participant', 'Participant'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='organization_memberships',
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('joined_at',)
        constraints = [
            models.UniqueConstraint(
                fields=('organization', 'user'),
                name='org_membership_user_unique',
            ),
        ]
        indexes = [
            models.Index(
                fields=('organization', 'role', 'is_active'),
                name='org_member_role_idx',
            ),
        ]

    def __str__(self):
        return f'{self.user} - {self.organization} ({self.role})'


class Team(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='teams',
    )
    name = models.CharField(max_length=100)
    join_code_digest = models.CharField(max_length=64, blank=True)
    league_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('name',)
        constraints = [
            models.UniqueConstraint(
                fields=('organization', 'name'),
                name='org_team_name_unique',
            ),
        ]

    def __str__(self):
        return self.name


class WeeklyLeaderboardReset(models.Model):
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='weekly_leaderboard_resets',
    )
    reset_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='weekly_leaderboard_resets',
    )
    reset_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-reset_at',)
        indexes = [
            models.Index(
                fields=('team', '-reset_at'),
                name='weekly_reset_team_date_idx',
            ),
        ]


class TeamMembership(models.Model):
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    membership = models.ForeignKey(
        OrganizationMembership,
        on_delete=models.CASCADE,
        related_name='team_assignments',
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('team', 'membership'),
                name='team_member_unique',
            ),
        ]

    def clean(self):
        if (
            self.team_id
            and self.membership_id
            and self.team.organization_id != self.membership.organization_id
        ):
            raise ValidationError({
                'team': 'The team and member must belong to the same organization.',
            })


class ScenarioCategory(models.Model):
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='scenario_categories',
    )
    name = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('name',)
        constraints = [
            models.UniqueConstraint(
                fields=('organization', 'name'),
                name='org_category_name_unique',
            ),
        ]

    def __str__(self):
        return self.name


class Scenario(models.Model):
    class Kind(models.TextChoices):
        PHISHING = 'phishing', 'Phishing'
        LEGITIMATE = 'legitimate', 'Legitimate'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        REVIEW = 'review', 'Review'
        LIVE = 'live', 'Live'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='scenarios',
    )
    category = models.ForeignKey(
        ScenarioCategory,
        on_delete=models.PROTECT,
        related_name='scenarios',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='created_scenarios',
    )
    title = models.CharField(max_length=200)
    sender_name = models.CharField(max_length=180, blank=True, default='')
    sender_address = models.EmailField(max_length=254, blank=True, default='')
    subject = models.CharField(max_length=200, blank=True, default='')
    body = models.TextField(blank=True, default='')
    link_text = models.CharField(max_length=180, blank=True, default='')
    link_url = models.URLField(max_length=500, blank=True, default='')
    explanation = models.TextField(blank=True, default='')
    kind = models.CharField(max_length=16, choices=Kind.choices)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('title',)
        indexes = [
            models.Index(
                fields=('organization', 'status'),
                name='scenario_org_status_idx',
            ),
        ]

    def clean(self):
        if (
            self.organization_id
            and self.category_id
            and self.organization_id != self.category.organization_id
        ):
            raise ValidationError({
                'category': 'The category must belong to the scenario organization.',
            })
        if self.pk and self.kind:
            original_kind = type(self).objects.only('kind').get(pk=self.pk).kind
            if original_kind != self.kind and self.attempts.exists():
                raise ValidationError({
                    'kind': 'A scenario classification cannot change after it has been played.',
                })

    def __str__(self):
        return self.title


class RedFlag(models.Model):
    code = models.SlugField(max_length=48, unique=True)
    label = models.CharField(max_length=100)
    description = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ('label',)

    def __str__(self):
        return self.label


class ScenarioRedFlag(models.Model):
    scenario = models.ForeignKey(
        Scenario,
        on_delete=models.CASCADE,
        related_name='red_flag_links',
    )
    red_flag = models.ForeignKey(
        RedFlag,
        on_delete=models.PROTECT,
        related_name='scenario_links',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('scenario', 'red_flag'),
                name='scenario_red_flag_unique',
            ),
        ]

    def __str__(self):
        return f'{self.scenario}: {self.red_flag}'


class TrainingRound(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'
        ABANDONED = 'abandoned', 'Abandoned'

    membership = models.ForeignKey(
        OrganizationMembership,
        on_delete=models.CASCADE,
        related_name='training_rounds',
    )
    round_number = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.IN_PROGRESS,
    )
    scenarios = models.ManyToManyField(
        'Scenario',
        through='TrainingRoundScenario',
        related_name='assigned_rounds',
    )
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-started_at',)
        constraints = [
            models.UniqueConstraint(
                fields=('membership', 'round_number'),
                name='round_member_number_unique',
            ),
            models.UniqueConstraint(
                fields=('membership',),
                condition=Q(status='in_progress'),
                name='member_one_active_round_unique',
            ),
            models.CheckConstraint(
                condition=Q(status='completed') | Q(completed_at__isnull=True),
                name='round_completion_time_consistent',
            ),
            models.CheckConstraint(
                condition=Q(completed_at__isnull=True)
                | Q(completed_at__gte=F('started_at')),
                name='round_time_order_valid',
            ),
        ]
        indexes = [
            models.Index(
                fields=('membership', 'started_at'),
                name='round_member_started_idx',
            ),
        ]

    def __str__(self):
        return f'Round {self.round_number}'


class TrainingRoundScenario(models.Model):
    training_round = models.ForeignKey(
        TrainingRound,
        on_delete=models.CASCADE,
        related_name='scenario_assignments',
    )
    scenario = models.ForeignKey(
        Scenario,
        on_delete=models.PROTECT,
        related_name='round_assignments',
    )
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ('position',)
        constraints = [
            models.UniqueConstraint(
                fields=('training_round', 'scenario'),
                name='round_scenario_assignment_unique',
            ),
            models.UniqueConstraint(
                fields=('training_round', 'position'),
                name='round_scenario_position_unique',
            ),
        ]


class ScenarioAttempt(models.Model):
    class Answer(models.TextChoices):
        PHISHING = 'phishing', 'Phishing'
        LEGITIMATE = 'legitimate', 'Legitimate'

    training_round = models.ForeignKey(
        TrainingRound,
        on_delete=models.CASCADE,
        related_name='attempts',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='scenario_attempts',
    )
    scenario = models.ForeignKey(
        Scenario,
        on_delete=models.PROTECT,
        related_name='attempts',
    )
    answer = models.CharField(max_length=16, choices=Answer.choices)
    response_time_ms = models.PositiveIntegerField()
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_legacy_duplicate = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ('submitted_at',)
        constraints = [
            models.UniqueConstraint(
                fields=('training_round', 'scenario'),
                name='round_scenario_attempt_unique',
            ),
            models.UniqueConstraint(
                fields=('user', 'scenario'),
                condition=Q(is_legacy_duplicate=False),
                name='user_scenario_attempt_unique',
            ),
        ]
        indexes = [
            models.Index(
                fields=('scenario', 'submitted_at'),
                name='attempt_scenario_date_idx',
            ),
        ]

    def clean(self):
        if (
            self.user_id
            and self.training_round_id
            and self.user_id != self.training_round.membership.user_id
        ):
            raise ValidationError({
                'user': 'The attempt user must own the training round.',
            })
        if (
            self.training_round_id
            and self.scenario_id
            and self.training_round.membership.organization_id
            != self.scenario.organization_id
        ):
            raise ValidationError({
                'scenario': 'The scenario and training round must belong to the same organization.',
            })

    @property
    def was_correct(self):
        return self.answer == self.scenario.kind


class AttemptRedFlag(models.Model):
    attempt = models.ForeignKey(
        ScenarioAttempt,
        on_delete=models.CASCADE,
        related_name='red_flag_outcomes',
    )
    scenario_red_flag = models.ForeignKey(
        ScenarioRedFlag,
        on_delete=models.PROTECT,
        related_name='attempt_outcomes',
    )
    detected = models.BooleanField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('attempt', 'scenario_red_flag'),
                name='attempt_flag_outcome_unique',
            ),
        ]
        indexes = [
            models.Index(
                fields=('scenario_red_flag', 'detected'),
                name='flag_detected_idx',
            ),
        ]

    def clean(self):
        if (
            self.attempt_id
            and self.scenario_red_flag_id
            and self.attempt.scenario_id
            != self.scenario_red_flag.scenario_id
        ):
            raise ValidationError({
                'scenario_red_flag': 'The red flag must belong to the attempted scenario.',
            })


class TrainingSchedule(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        CANCELLED = 'cancelled', 'Cancelled'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='training_schedules',
    )
    lab = models.ForeignKey(
        'learn.EmailLab',
        on_delete=models.PROTECT,
        related_name='training_schedules',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='created_training_schedules',
    )
    scheduled_at = models.DateTimeField()
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.SCHEDULED,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    assigned_members = models.ManyToManyField(
        OrganizationMembership,
        through='TrainingScheduleAssignment',
        related_name='training_schedules',
    )

    class Meta:
        ordering = ('scheduled_at', 'pk')
        indexes = [
            models.Index(fields=('organization', 'status', 'scheduled_at'), name='train_sched_org_status_idx'),
        ]

    def clean(self):
        if (
            self.organization_id
            and self.lab_id
            and self.lab.organization_id not in (None, self.organization_id)
        ):
            raise ValidationError({
                'lab': 'The training lab must be global or belong to this organization.',
            })

    def __str__(self):
        return f'{self.lab.title} ({self.scheduled_at})'


class TrainingScheduleAssignment(models.Model):
    schedule = models.ForeignKey(
        TrainingSchedule,
        on_delete=models.CASCADE,
        related_name='assignments',
    )
    membership = models.ForeignKey(
        OrganizationMembership,
        on_delete=models.CASCADE,
        related_name='scheduled_training_assignments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('schedule', 'membership'),
                name='train_sched_member_unique',
            ),
        ]

    def clean(self):
        if (
            self.schedule_id
            and self.membership_id
            and self.schedule.organization_id != self.membership.organization_id
        ):
            raise ValidationError({
                'membership': 'Assigned users must belong to the schedule organization.',
            })


class TrainingNotification(models.Model):
    schedule = models.ForeignKey(
        TrainingSchedule,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications',
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='training_notifications',
    )
    title = models.CharField(max_length=80, default='Training scheduled')
    training_name = models.CharField(max_length=180)
    scheduled_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=('schedule', 'recipient'),
                name='train_notice_schedule_user_unique',
            ),
        ]
        indexes = [
            models.Index(fields=('recipient', 'read_at', 'created_at'), name='train_notice_user_read_idx'),
        ]
