import json

from django.contrib import admin
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Avg, Count, Q
from django.db import transaction
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import path, reverse
from django.utils.html import format_html

from .models import (
    EmailLab, EmailLabAttachment, EmailLabLink, EmailLabPathStep,
    EmailLabRedFlag, LearningModule, LearningPath, OrganizationEmailLabVisibility,
    LabAttempt, LabFlagOutcome,
)


class StaffLibraryAdminAccess:
    """Keep the global learning library and its results platform-admin only."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


class StaffLibraryContentAccess(StaffLibraryAdminAccess):
    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class StaffLibraryInlineAccess:
    def has_add_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class LabRedFlagInline(StaffLibraryInlineAccess, admin.TabularInline):
    model = EmailLabRedFlag
    extra = 0

    def get_readonly_fields(self, request, obj=None):
        return ('code', 'label', 'element', 'explanation', 'highlight_texts') if obj and obj.is_builtin else ()


class LabLinkInline(StaffLibraryInlineAccess, admin.TabularInline):
    model = EmailLabLink
    extra = 0

    def get_readonly_fields(self, request, obj=None):
        return ('display_text', 'real_url', 'is_malicious', 'order') if obj and obj.is_builtin else ()


class LabAttachmentInline(StaffLibraryInlineAccess, admin.TabularInline):
    model = EmailLabAttachment
    extra = 0

    def get_readonly_fields(self, request, obj=None):
        return ('name', 'file_type', 'size_label', 'flagged') if obj and obj.is_builtin else ()


class PathLabStepInline(StaffLibraryInlineAccess, admin.TabularInline):
    model = EmailLabPathStep
    extra = 0
    autocomplete_fields = ('lab',)
    fields = ('lab', 'order')


class LearningModuleInline(StaffLibraryInlineAccess, admin.TabularInline):
    model = LearningModule
    extra = 0
    fields = (
        'title', 'slug', 'summary', 'content', 'estimated_minutes',
        'display_order', 'is_published',
    )
    show_change_link = True


@admin.register(LearningPath)
class LearningPathAdmin(StaffLibraryContentAccess, admin.ModelAdmin):
    change_list_template = 'admin/learn/learningpath/change_list.html'
    list_display = (
        'title', 'category', 'difficulty', 'is_published', 'display_order',
        'updated_at',
    )
    list_filter = ('is_published', 'difficulty', 'category')
    search_fields = ('title', 'description', 'category')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')
    inlines = (LearningModuleInline, PathLabStepInline)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            module_count=Count('modules', distinct=True),
            published_module_count=Count(
                'modules', filter=Q(modules__is_published=True), distinct=True,
            ),
            lab_step_count=Count('email_lab_steps', distinct=True),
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
            'library_lab_count': EmailLab.objects.count(),
        })
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(LearningModule)
class LearningModuleAdmin(StaffLibraryContentAccess, admin.ModelAdmin):
    list_display = ('title', 'path', 'is_published', 'display_order', 'updated_at')
    list_filter = ('is_published', 'path__category')
    search_fields = ('title', 'summary', 'content', 'path__title')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('created_at', 'updated_at')


@admin.register(EmailLab)
class EmailLabAdmin(StaffLibraryContentAccess, admin.ModelAdmin):
    change_list_template = 'admin/learn/emaillab/change_list.html'
    list_filter = ('is_active', 'is_builtin', 'difficulty', 'category', 'organization')
    search_fields = ('title', 'slug', 'sender_name', 'sender_email', 'subject', 'category')
    readonly_fields = ('created_at', 'updated_at', 'is_builtin')
    inlines = (LabRedFlagInline, LabLinkInline, LabAttachmentInline)
    actions = ('publish_selected', 'unpublish_selected', 'duplicate_selected', 'export_selected_json', 'delete_custom_selected')
    list_display = ('title', 'difficulty', 'category', 'is_active', 'is_builtin', 'completion_count', 'average_score', 'preview_link', 'organization', 'updated_at')
    fieldsets = (
        ('Library', {'fields': ('title', 'slug', 'difficulty', 'category', 'technique_tags', 'order', 'is_active', 'is_builtin', 'organization', 'learning_module')}),
        ('Inbox content', {'fields': ('sender_name', 'sender_email', 'reply_to', 'recipient', 'subject', 'sent_at', 'body_html', 'header_summary')}),
        ('Answer key (staff only)', {'fields': ('is_phishing', 'correct_verdict', 'explanation', 'safe_action', 'hints', 'mitre_attack', 'points_value', 'estimated_time')}),
        ('Audit', {'fields': ('created_at', 'updated_at')}),
    )

    @admin.action(description='Publish selected labs')
    def publish_selected(self, request, queryset):
        queryset.filter(is_builtin=False).update(is_active=True)

    @admin.action(description='Unpublish selected labs')
    def unpublish_selected(self, request, queryset):
        queryset.filter(is_builtin=False).update(is_active=False)

    @admin.action(description='Delete selected custom labs')
    def delete_custom_selected(self, request, queryset):
        queryset.filter(is_builtin=False, attempts__isnull=True).distinct().delete()

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.is_builtin:
            return tuple(field.name for field in self.model._meta.fields)
        return super().get_readonly_fields(request, obj)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            scored_completion_count=Count('attempts', filter=Q(attempts__is_scored=True), distinct=True),
            scored_average=Avg('attempts__score', filter=Q(attempts__is_scored=True)),
        )

    def get_urls(self):
        custom = [
            path('import-json/', self.admin_site.admin_view(self.import_json_view), name='learn_emaillab_import'),
            path('<path:object_id>/preview/', self.admin_site.admin_view(self.preview_view), name='learn_emaillab_preview'),
        ]
        return custom + super().get_urls()

    def import_json_view(self, request):
        if not self.has_add_permission(request):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        error = ''
        if request.method == 'POST':
            uploaded = request.FILES.get('file')
            if uploaded is None or uploaded.size > 2_000_000:
                error = 'Choose a JSON file smaller than 2 MB.'
            else:
                try:
                    rows = json.loads(uploaded.read().decode('utf-8'))
                    if not isinstance(rows, list) or len(rows) > 100:
                        raise ValueError('The JSON file must contain a list of at most 100 labs.')
                    imported = 0
                    with transaction.atomic():
                        for row in rows:
                            if not isinstance(row, dict):
                                raise ValueError('Each lab must be a JSON object.')
                            links = row.pop('links', [])
                            attachments = row.pop('attachments', [])
                            flags = row.pop('red_flags', [])
                            row.pop('id', None)
                            row.pop('created_at', None)
                            row.pop('updated_at', None)
                            row['is_builtin'] = False
                            if 'organization' in row:
                                row['organization_id'] = row.pop('organization')
                            if 'learning_module' in row:
                                row['learning_module_id'] = row.pop('learning_module')
                            allowed = {name for field in EmailLab._meta.fields if field.name not in {'id', 'created_at', 'updated_at'} for name in (field.name, field.attname)}
                            if set(row) - allowed:
                                raise ValueError('The JSON includes unsupported lab fields.')
                            lab = EmailLab(**row)
                            lab.full_clean()
                            lab.save()
                            for item in links:
                                link = EmailLabLink(lab=lab, **item)
                                link.full_clean()
                                link.save()
                            for item in attachments:
                                attachment = EmailLabAttachment(lab=lab, **item)
                                attachment.full_clean()
                                attachment.save()
                            for item in flags:
                                flag = EmailLabRedFlag(lab=lab, **item)
                                flag.full_clean()
                                flag.save()
                            imported += 1
                    messages.success(request, f'Imported {imported} labs as administrator-managed content.')
                    from django.shortcuts import redirect
                    return redirect('admin:learn_emaillab_changelist')
                except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError, ValidationError) as exc:
                    error = str(exc) or 'The JSON file could not be imported.'
        return render(request, 'admin/learn/emaillab/import.html', {
            'opts': self.model._meta, 'title': 'Import email labs', 'error': error,
        })

    def preview_link(self, obj):
        return format_html('<a href="{}">Preview</a>', reverse('admin:learn_emaillab_preview', args=[obj.pk]))
    preview_link.short_description = 'Preview'

    def preview_view(self, request, object_id):
        obj = get_object_or_404(EmailLab, pk=object_id)
        if not self.has_view_permission(request, obj):
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        return render(request, 'admin/learn/emaillab/preview.html', {
            'opts': self.model._meta, 'title': f'Preview: {obj.title}', 'lab': obj,
        })

    @admin.action(description='Duplicate selected labs as unpublished drafts')
    def duplicate_selected(self, request, queryset):
        from django.utils.crypto import get_random_string
        for source in queryset:
            fields = {
                field.name: getattr(source, field.name)
                for field in EmailLab._meta.fields
                if not field.primary_key and field.name not in {'created_at', 'updated_at', 'is_builtin'}
            }
            fields.update(
                title=f'{source.title} (copy)'[:180],
                slug=f'{source.slug[:160]}-copy-{get_random_string(6).lower()}',
                is_active=False, is_builtin=False,
            )
            clone = EmailLab.objects.create(**fields)
            for link in source.links.all():
                EmailLabLink.objects.create(lab=clone, display_text=link.display_text, real_url=link.real_url, is_malicious=link.is_malicious, order=link.order)
            for attachment in source.attachments.all():
                EmailLabAttachment.objects.create(lab=clone, name=attachment.name, file_type=attachment.file_type, size_label=attachment.size_label, flagged=attachment.flagged)
            for flag in source.red_flags.all():
                EmailLabRedFlag.objects.create(lab=clone, code=flag.code, label=flag.label, element=flag.element, explanation=flag.explanation, highlight_texts=flag.highlight_texts)

    @admin.action(description='Export selected labs as JSON')
    def export_selected_json(self, request, queryset):
        records = []
        for lab in queryset.prefetch_related('links', 'attachments', 'red_flags'):
            record = {
                field.name: field.value_from_object(lab)
                for field in EmailLab._meta.fields
                if field.name not in {'id', 'created_at', 'updated_at'}
            }
            record.update({
                'links': list(lab.links.values('display_text', 'real_url', 'is_malicious', 'order')),
                'attachments': list(lab.attachments.values('name', 'file_type', 'size_label', 'flagged')),
                'red_flags': list(lab.red_flags.values('code', 'label', 'element', 'explanation', 'highlight_texts')),
            })
            records.append(record)
        response = HttpResponse(json.dumps(records, cls=DjangoJSONEncoder, indent=2), content_type='application/json')
        response['Content-Disposition'] = 'attachment; filename="clickwise-email-labs.json"'
        return response

    @admin.display(description='Completions', ordering='scored_completion_count')
    def completion_count(self, obj):
        return obj.scored_completion_count

    @admin.display(description='Average points', ordering='scored_average')
    def average_score(self, obj):
        return round(obj.scored_average, 1) if obj.scored_average is not None else '—'

    def has_delete_permission(self, request, obj=None):
        if obj and obj.is_builtin:
            return False
        return request.user.is_superuser

    def save_model(self, request, obj, form, change):
        if not change:
            obj.is_builtin = False
        super().save_model(request, obj, form, change)


@admin.register(EmailLabPathStep)
class EmailLabPathStepAdmin(StaffLibraryContentAccess, admin.ModelAdmin):
    list_display = ('path', 'lab', 'order')
    list_filter = ('path', 'lab__difficulty')


@admin.register(OrganizationEmailLabVisibility)
class OrganizationEmailLabVisibilityAdmin(StaffLibraryContentAccess, admin.ModelAdmin):
    list_display = ('organization', 'lab', 'is_hidden', 'updated_at')
    list_filter = ('organization', 'is_hidden')
    search_fields = ('organization__name', 'lab__title')


@admin.register(LabAttempt)
class LabAttemptAdmin(StaffLibraryAdminAccess, admin.ModelAdmin):
    list_display = ('user', 'lab', 'organization', 'verdict', 'score', 'hints_used', 'status', 'is_scored', 'completed_at')
    list_filter = ('organization', 'lab__difficulty', 'lab', 'status', 'is_scored', 'completed_at')
    search_fields = ('user__username', 'user__email', 'lab__title', 'organization__name')
    readonly_fields = tuple(field.name for field in LabAttempt._meta.fields)
    date_hierarchy = 'completed_at'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LabFlagOutcome)
class LabFlagOutcomeAdmin(StaffLibraryAdminAccess, admin.ModelAdmin):
    list_display = ('attempt', 'red_flag', 'found')
    list_filter = ('found', 'red_flag__lab__difficulty', 'red_flag__lab')
    search_fields = ('attempt__user__username', 'red_flag__label')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
