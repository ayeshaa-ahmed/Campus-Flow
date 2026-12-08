from django.contrib import admin

from teachers.models import TeacherProfile


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ('staff_id', 'full_name', 'department', 'user')
    list_filter = ('department',)
    search_fields = ('staff_id', 'user__username', 'user__first_name', 'user__last_name', 'user__email')
    readonly_fields = ('created_at',)

    @admin.display(description='Name', ordering='user__last_name')
    def full_name(self, obj):
        return obj.user.get_full_name() or obj.user.username
