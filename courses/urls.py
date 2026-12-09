from django.urls import path

from courses import views

app_name = 'courses'
urlpatterns = [
    path('', views.course_list, name='list'),
    path('create/', views.course_create, name='create'),
    path('<int:course_id>/', views.course_detail, name='detail'),
    path('<int:course_id>/edit/', views.course_edit, name='edit'),
    path('<int:course_id>/toggle/', views.course_toggle, name='toggle'),
    path('enrollments/<int:enrollment_id>/toggle/', views.enrollment_toggle, name='enrollment_toggle'),
]
