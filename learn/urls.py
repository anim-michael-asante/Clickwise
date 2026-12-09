from django.urls import path

from . import views

app_name = 'learn'

urlpatterns = [
    path('', views.paths, name='paths'),
    path('modules/', views.modules, name='modules'),
    path('labs/', views.labs, name='labs'),
    path('labs/random/', views.random_lab, name='random-lab'),
    path('labs/<slug:slug>/', views.lab_detail, name='lab-detail'),
    path('labs/<slug:slug>/hint/', views.lab_hint, name='lab-hint'),
    path('labs/<slug:slug>/submit/', views.lab_submit, name='lab-submit'),
    path('labs/result/<int:attempt_id>/', views.lab_result, name='lab-result'),
    path('path/<slug:slug>/', views.path_detail, name='path-detail'),
    path('path/<slug:path_slug>/module/<slug:module_slug>/', views.module_detail, name='module-detail'),
    path('coming-soon/<slug:section>/', views.coming_soon, name='coming-soon'),
]
