from django.urls import path

from students.views import my_profile

app_name = 'students'
urlpatterns = [path('me/', my_profile, name='my_profile')]
