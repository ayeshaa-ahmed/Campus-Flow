from django.urls import path

from dashboard import views

app_name = 'dashboard'
urlpatterns = [
    path('', views.home, name='home'),
    path('admin-dashboard/', views.admin_dashboard, name='admin'),
    path('teacher-dashboard/', views.teacher_dashboard, name='teacher'),
    path('student-dashboard/', views.student_dashboard, name='student'),
]
