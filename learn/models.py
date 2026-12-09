from django.db import models
from django.utils.text import slugify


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
