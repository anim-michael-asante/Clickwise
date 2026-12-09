from django.contrib import admin
from django.db.models import Count, Q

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
    change_list_template = 'admin/learn/learningpath/change_list.html'
    list_display = (
        'title', 'category', 'difficulty', 'is_published', 'display_order',
        'updated_at',
    )
    list_filter = ('is_published', 'difficulty', 'category')
    search_fields = ('title', 'description', 'category')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')
    inlines = (LearningModuleInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            module_count=Count('modules'),
            published_module_count=Count(
                'modules', filter=Q(modules__is_published=True),
            ),
        )

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context.update({
            'active_section': 'library',
            'library_path_count': LearningPath.objects.count(),
            'library_published_path_count': LearningPath.objects.filter(
                is_published=True,
            ).count(),
            'library_module_count': LearningModule.objects.count(),
        })
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(LearningModule)
class LearningModuleAdmin(admin.ModelAdmin):
    list_display = ('title', 'path', 'is_published', 'display_order', 'updated_at')
    list_filter = ('is_published', 'path__category')
    search_fields = ('title', 'summary', 'content', 'path__title')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')
