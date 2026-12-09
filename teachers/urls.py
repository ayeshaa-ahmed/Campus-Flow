from django.urls import path

from teachers.views import my_profile

app_name = 'teachers'
urlpatterns = [path('me/', my_profile, name='my_profile')]
