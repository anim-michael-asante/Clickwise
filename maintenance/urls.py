from django.urls import path

from . import views

app_name = 'maintenance'

urlpatterns = [
    path('', views.control, name='control'),
    path('status/', views.status, name='status'),
    path('notifications/read/', views.notifications_read, name='notifications-read'),
]
