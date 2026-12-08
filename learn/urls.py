from django.urls import path

from . import views

app_name = 'learn'

urlpatterns = [
    path('', views.paths, name='paths'),
    path('coming-soon/<slug:section>/', views.coming_soon, name='coming-soon'),
    path('path/<slug:slug>/', views.path_detail, name='path-detail'),
]
