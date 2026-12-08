from django.urls import path

from dashboard.admin_views import admin_dashboard

app_name = 'dashboard'
urlpatterns = [
    path('admin-dashboard/', admin_dashboard, name='admin'),
]
