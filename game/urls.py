from django.urls import path

from . import views

app_name = 'game'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('sections/<slug:slug>/', views.section, name='section'),
]
