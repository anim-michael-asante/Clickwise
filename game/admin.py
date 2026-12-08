from django.contrib import admin

from .models import RedFlag, Scenario, ScenarioCategory, ScenarioRedFlag


class ScenarioRedFlagInline(admin.TabularInline):
    model = ScenarioRedFlag
    extra = 1
    autocomplete_fields = ('red_flag',)


@admin.register(Scenario)
class ScenarioAdmin(admin.ModelAdmin):
    list_display = ('title', 'organization', 'category', 'kind', 'status', 'updated_at')
    list_filter = ('organization', 'kind', 'status', 'category')
    search_fields = ('title', 'subject', 'sender_name', 'sender_address')
    readonly_fields = ('created_at', 'updated_at')
    inlines = (ScenarioRedFlagInline,)
    fieldsets = (
        ('Workspace', {'fields': ('organization', 'category', 'status')}),
        ('Email shown to participants', {
            'fields': (
                'title', 'sender_name', 'sender_address', 'subject', 'body',
                'link_text', 'link_url',
            ),
        }),
        ('Answer key and learning feedback', {'fields': ('kind', 'explanation')}),
        ('Audit', {'fields': ('created_by', 'created_at', 'updated_at')}),
    )


@admin.register(ScenarioCategory)
class ScenarioCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'organization', 'created_at')
    list_filter = ('organization',)
    search_fields = ('name',)


@admin.register(RedFlag)
class RedFlagAdmin(admin.ModelAdmin):
    list_display = ('label', 'code')
    search_fields = ('label', 'code', 'description')
