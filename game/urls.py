from django.urls import path

from . import views

app_name = 'game'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('teams/create/', views.create_team, name='team-create'),
    path('teams/<int:team_id>/edit/', views.edit_team, name='team-edit'),
    path('teams/<int:team_id>/join-code/reset/', views.reset_team_join_code, name='team-join-code-reset'),
    path('leaderboard/reset-weekly/', views.reset_weekly_leaderboard, name='leaderboard-reset-weekly'),
    path('sections/<slug:slug>/', views.section, name='section'),
]
