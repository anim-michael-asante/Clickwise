from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from .sanitization import sanitize_email_html


class LearningPath(models.Model):
    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        INTERMEDIATE = 'intermediate', 'Intermediate'
        HARD = 'hard', 'Hard'

    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    category = models.CharField(max_length=80, default='Email Scam & Phishing')
    description = models.CharField(max_length=400)
    difficulty = models.CharField(
        max_length=16, choices=Difficulty.choices, default=Difficulty.EASY,
    )
    estimated_minutes = models.PositiveSmallIntegerField(default=5)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('display_order', 'title')

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class LearningModule(models.Model):
    path = models.ForeignKey(
        LearningPath, on_delete=models.CASCADE, related_name='modules',
    )
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, blank=True)
    summary = models.CharField(max_length=400, blank=True)
    content = models.TextField(help_text='Plain text lesson content shown to participants.')
    estimated_minutes = models.PositiveSmallIntegerField(default=5)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('display_order', 'title')
        constraints = [
            models.UniqueConstraint(
                fields=('path', 'slug'), name='learn_module_slug_per_path_unique',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.path}: {self.title}'


FICTIONAL_TLDS = ('.test', '.example', '.invalid')


def validate_fictional_email(value):
    if not value:
        return
    if value.count('@') != 1:
        raise ValidationError('Enter an email address on a fictional domain.')
    domain = value.rsplit('@', 1)[-1].lower().rstrip('.')
    if not any(domain.endswith(tld) for tld in FICTIONAL_TLDS):
        raise ValidationError('Use a fictional email domain ending in .test, .example, or .invalid.')


def validate_fictional_url(value):
    if not value:
        return
    parsed = urlsplit(value)
    host = (parsed.hostname or '').lower().rstrip('.')
    if parsed.scheme not in {'http', 'https'} or not any(host.endswith(tld) for tld in FICTIONAL_TLDS):
        raise ValidationError('Use an http(s) URL on a fictional .test, .example, or .invalid domain.')
    if parsed.username or parsed.password:
        raise ValidationError('URLs cannot contain embedded credentials.')


class EmailLab(models.Model):
    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        MEDIUM = 'medium', 'Medium'
        HARD = 'hard', 'Hard'

    slug = models.SlugField(max_length=180, unique=True)
    title = models.CharField(max_length=180)
    difficulty = models.CharField(max_length=12, choices=Difficulty.choices)
    is_phishing = models.BooleanField()
    category = models.CharField(max_length=80)
    technique_tags = models.JSONField(default=list, blank=True)
    sender_name = models.CharField(max_length=180)
    sender_email = models.EmailField(max_length=254, validators=[validate_fictional_email])
    reply_to = models.EmailField(max_length=254, blank=True, validators=[validate_fictional_email])
    recipient = models.EmailField(max_length=254, blank=True, validators=[validate_fictional_email])
    subject = models.CharField(max_length=200)
    sent_at = models.DateTimeField(default=timezone.now)
    body_html = models.TextField()
    header_summary = models.JSONField(default=dict, blank=True)
    hints = models.JSONField(default=list, blank=True)
    correct_verdict = models.CharField(max_length=16, choices=(('phishing', 'Phishing'), ('legitimate', 'Legitimate')))
    explanation = models.TextField()
    safe_action = models.TextField()
    mitre_attack = models.CharField(max_length=80, blank=True)
    points_value = models.PositiveSmallIntegerField(default=10)
    estimated_time = models.PositiveSmallIntegerField(default=2)
    is_active = models.BooleanField(default=False)
    is_builtin = models.BooleanField(default=False, editable=False)
    organization = models.ForeignKey(
        'game.Organization', null=True, blank=True, on_delete=models.CASCADE,
        related_name='custom_email_labs',
    )
    learning_module = models.ForeignKey(
        LearningModule, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='email_labs',
    )
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('order', 'title')
        indexes = [
            models.Index(fields=('is_active', 'difficulty', 'order'), name='lab_active_level_order_idx'),
            models.Index(fields=('organization', 'is_active'), name='lab_org_active_idx'),
        ]

    def clean(self):
        if self.correct_verdict and self.is_phishing != (self.correct_verdict == 'phishing'):
            raise ValidationError({'correct_verdict': 'The verdict must match the lab answer key.'})
        if self.is_builtin and self.organization_id:
            raise ValidationError({'organization': 'Built-in labs must be global.'})
        if self.learning_module_id and self.learning_module.is_published is False and self.is_active:
            raise ValidationError({'learning_module': 'Active labs must be attached to a published module.'})

    def save(self, *args, **kwargs):
        validate_fictional_email(self.sender_email)
        validate_fictional_email(self.reply_to)
        validate_fictional_email(self.recipient)
        self.body_html = sanitize_email_html(self.body_html)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class EmailLabLink(models.Model):
    lab = models.ForeignKey(EmailLab, on_delete=models.CASCADE, related_name='links')
    display_text = models.CharField(max_length=180)
    real_url = models.URLField(max_length=500, validators=[validate_fictional_url])
    is_malicious = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('order', 'pk')

    def __str__(self):
        return self.display_text

    def save(self, *args, **kwargs):
        validate_fictional_url(self.real_url)
        super().save(*args, **kwargs)


class EmailLabAttachment(models.Model):
    lab = models.ForeignKey(EmailLab, on_delete=models.CASCADE, related_name='attachments')
    name = models.CharField(max_length=180)
    file_type = models.CharField(max_length=80)
    size_label = models.CharField(max_length=40, blank=True)
    flagged = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class EmailLabRedFlag(models.Model):
    class Element(models.TextChoices):
        SENDER = 'sender', 'Sender'
        SUBJECT = 'subject', 'Subject'
        BODY = 'body', 'Message body'
        LINK = 'link', 'Link'
        ATTACHMENT = 'attachment', 'Attachment'
        HEADER = 'header', 'Email headers'

    lab = models.ForeignKey(EmailLab, on_delete=models.CASCADE, related_name='red_flags')
    code = models.SlugField(max_length=64)
    label = models.CharField(max_length=140)
    element = models.CharField(max_length=16, choices=Element.choices)
    explanation = models.CharField(max_length=500)
    highlight_texts = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ('element', 'pk')
        constraints = [
            models.UniqueConstraint(fields=('lab', 'code'), name='email_lab_flag_code_unique'),
        ]

    def __str__(self):
        return self.label


class OrganizationEmailLabVisibility(models.Model):
    organization = models.ForeignKey(
        'game.Organization', on_delete=models.CASCADE, related_name='email_lab_visibility',
    )
    lab = models.ForeignKey(
        EmailLab, on_delete=models.CASCADE, related_name='organization_visibility',
    )
    is_hidden = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('organization', 'lab'), name='org_email_lab_visibility_unique'),
        ]


class EmailLabPathStep(models.Model):
    path = models.ForeignKey(LearningPath, on_delete=models.CASCADE, related_name='email_lab_steps')
    lab = models.ForeignKey(EmailLab, on_delete=models.CASCADE, related_name='path_steps')
    order = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ('order',)
        constraints = [
            models.UniqueConstraint(fields=('path', 'lab'), name='email_lab_path_step_unique'),
            models.UniqueConstraint(fields=('path', 'order'), name='email_lab_path_order_unique'),
        ]


class LabAttempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='email_lab_attempts')
    lab = models.ForeignKey(EmailLab, on_delete=models.PROTECT, related_name='attempts')
    organization = models.ForeignKey(
        'game.Organization', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='email_lab_attempts',
    )
    verdict = models.CharField(max_length=16, blank=True, choices=(('phishing', 'Phishing'), ('legitimate', 'Legitimate')))
    flags_selected = models.JSONField(default=list, blank=True)
    flags_found = models.JSONField(default=list, blank=True)
    false_flags = models.JSONField(default=list, blank=True)
    score = models.PositiveIntegerField(default=0)
    time_taken = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    hints_used = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IN_PROGRESS)
    is_scored = models.BooleanField(default=False)

    class Meta:
        ordering = ('-started_at',)
        constraints = [
            models.UniqueConstraint(fields=('user', 'lab'), condition=Q(is_scored=True), name='scored_lab_attempt_unique'),
            models.UniqueConstraint(fields=('user', 'lab'), condition=Q(status='in_progress'), name='active_lab_attempt_unique'),
        ]
        indexes = [
            models.Index(fields=('organization', 'completed_at'), name='lab_org_completed_idx'),
            models.Index(fields=('lab', 'completed_at'), name='lab_attempt_date_idx'),
            models.Index(fields=('user', 'completed_at'), name='lab_user_completed_idx'),
            models.Index(fields=('status', 'started_at'), name='lab_status_started_idx'),
        ]


class LabFlagOutcome(models.Model):
    attempt = models.ForeignKey(LabAttempt, on_delete=models.CASCADE, related_name='flag_outcomes')
    red_flag = models.ForeignKey(EmailLabRedFlag, on_delete=models.PROTECT, related_name='outcomes')
    found = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('attempt', 'red_flag'), name='lab_attempt_redflag_unique'),
        ]
