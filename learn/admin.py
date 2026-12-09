from django.contrib import admin

from .models import LearningModule, LearningPath


class LearningModuleInline(admin.TabularInline):
    model = LearningModule
    extra = 0
    fields = (
        'title', 'slug', 'summary', 'content', 'estimated_minutes',
        'display_order', 'is_published',
    )
    show_change_link = True


@admin.register(LearningPath)
class LearningPathAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'category', 'difficulty', 'is_published', 'display_order',
        'updated_at',
    )
    list_filter = ('is_published', 'difficulty', 'category')
    search_fields = ('title', 'description', 'category')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')
    inlines = (LearningModuleInline,)


@admin.register(LearningModule)
class LearningModuleAdmin(admin.ModelAdmin):
    list_display = ('title', 'path', 'is_published', 'display_order', 'updated_at')
    list_filter = ('is_published', 'path__category')
    search_fields = ('title', 'summary', 'content', 'path__title')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')
