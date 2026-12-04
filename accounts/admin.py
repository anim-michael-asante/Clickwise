from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.admin.sites import NotRegistered

from .models import UserProfile

User = get_user_model()


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    extra = 1
    max_num = 1


class ClickwiseUserAdmin(DjangoUserAdmin):
    list_display = (
        'username',
        'email',
        'first_name',
        'middle_name',
        'last_name',
        'is_staff',
    )
    search_fields = (*DjangoUserAdmin.search_fields, 'profile__middle_name')
    inlines = (UserProfileInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('profile')

    @admin.display(description='Middle name', ordering='profile__middle_name')
    def middle_name(self, user):
        try:
            return user.profile.middle_name
        except UserProfile.DoesNotExist:
            return ''


try:
    admin.site.unregister(User)
except NotRegistered:
    pass

admin.site.register(User, ClickwiseUserAdmin)
