from django.contrib.auth.views import LogoutView, PasswordChangeView, PasswordChangeDoneView
from django.urls import path

from accounts.views import (CampusLoginView, people_list, person_create, person_delete, person_detail,
                            person_edit, register, registration_decision, registration_requests,
                            toggle_account)

app_name = 'accounts'
urlpatterns = [
    path('login/', CampusLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('register/<str:role>/', register, name='register'),
    path('password/change/', PasswordChangeView.as_view(template_name='accounts/password_change.html', success_url='/accounts/password/change/done/'), name='password_change'),
    path('password/change/done/', PasswordChangeDoneView.as_view(template_name='accounts/password_change_done.html'), name='password_change_done'),
    path('admin/requests/', registration_requests, name='registration_requests'),
    path('admin/requests/<int:user_id>/<str:decision>/', registration_decision, name='registration_decision'),
    path('admin/people/create/', person_create, name='person_create'),
    path('admin/people/<int:user_id>/', person_detail, name='person_detail'),
    path('admin/people/<int:user_id>/edit/', person_edit, name='person_edit'),
    path('admin/people/<int:user_id>/toggle/', toggle_account, name='toggle_account'),
    path('admin/people/<int:user_id>/delete/', person_delete, name='person_delete'),
    path('admin/people/<str:role>/', people_list, name='people'),
]
