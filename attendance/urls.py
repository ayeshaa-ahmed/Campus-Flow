from django.urls import path

from attendance import views

app_name = 'attendance'
urlpatterns = [
    path('', views.my_attendance, name='my_attendance'),
    path('teacher/', views.assigned_courses, name='teacher_courses'),
    path('teacher/course/<int:course_id>/', views.teacher_course_detail, name='teacher_course_detail'),
    path('teacher/course/<int:course_id>/record/', views.record_attendance, name='record'),
    path('teacher/course/<int:course_id>/history/', views.attendance_history, name='history'),
    path('teacher/record/<int:attendance_id>/edit/', views.attendance_edit, name='edit'),
]
