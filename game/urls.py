from django.urls import path

from . import views

app_name = 'game'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('workspace/create/', views.create_workspace, name='workspace-create'),
    path('users/create/', views.create_participant, name='user-create'),
    path('users/attach/', views.attach_existing_participant, name='user-attach'),
    path('participants/', views.participants, name='participants'),
    path('participants/<int:user_id>/edit/', views.update_participant, name='participant-update'),
    path('participants/<int:user_id>/delete/', views.delete_participant, name='participant-delete'),
    path('teams/create/', views.create_team, name='team-create'),
    path('teams/<int:team_id>/edit/', views.edit_team, name='team-edit'),
    path('teams/<int:team_id>/join-code/reset/', views.reset_team_join_code, name='team-join-code-reset'),
    path('leaderboard/reset-weekly/', views.reset_weekly_leaderboard, name='leaderboard-reset-weekly'),
    path('sections/<slug:slug>/', views.section, name='section'),
]
