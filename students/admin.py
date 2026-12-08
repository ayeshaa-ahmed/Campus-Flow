from django.contrib import admin

from students.models import StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('student_id', 'full_name', 'department', 'semester', 'user')
    list_filter = ('department', 'semester')
    search_fields = ('student_id', 'user__username', 'user__first_name', 'user__last_name', 'user__email')
    readonly_fields = ('created_at',)

    @admin.display(description='Name', ordering='user__last_name')
    def full_name(self, obj):
        return obj.user.get_full_name() or obj.user.username
