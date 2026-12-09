from django.urls import path

from . import views

app_name = 'learn'

urlpatterns = [
    path('', views.paths, name='paths'),
    path('modules/', views.modules, name='modules'),
    path('path/<slug:slug>/', views.path_detail, name='path-detail'),
    path('path/<slug:path_slug>/module/<slug:module_slug>/', views.module_detail, name='module-detail'),
    path('coming-soon/<slug:section>/', views.coming_soon, name='coming-soon'),
]
