from django.urls import path

from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.dashboard, name='index'),
    path('kpis/', views.kpis, name='kpis'),
    path('api/accuracy-trend/', views.accuracy_trend, name='accuracy-trend'),
    path('api/attempts-by-lab/', views.attempts_by_lab, name='attempts-by-lab'),
    path('api/missed-flags/', views.missed_flags, name='missed-flags'),
    path('api/outcomes/', views.outcomes, name='outcomes'),
    path(
        'api/accuracy-by-difficulty/',
        views.accuracy_by_difficulty,
        name='accuracy-by-difficulty',
    ),
    path('api/points-active/', views.points_active, name='points-active'),
    path('export.pdf', views.export_pdf, name='export-pdf'),
    path('export.csv', views.export_csv, name='export-csv'),
    path('activity/<str:kind>/<int:object_id>/', views.activity_detail, name='activity-detail'),
    path(
        'reminders/<int:user_id>/',
        views.send_reminder,
        name='send-reminder',
    ),
]
