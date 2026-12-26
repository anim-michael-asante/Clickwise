from django.urls import path

from . import views

app_name = 'game'

urlpatterns = [
    path('practice/', views.player_home, name='player-home'),
    path('practice/play/', views.player_play_page, name='player-play-page'),
    path('practice/league/board/', views.player_league_page, name='player-league-page'),
    path('practice/round/start/', views.start_round, name='player-start-round'),
    path('practice/round/current/', views.current_play, name='player-current'),
    path('practice/round/answer/', views.submit_answer, name='player-answer'),
    path('practice/round/next/', views.next_player_screen, name='player-next'),
    path('practice/league/', views.player_league, name='player-league'),
    path('practice/summary/', views.player_summary, name='player-summary'),
    path('practice/team/join/', views.join_team, name='player-team-join'),
    path('', views.dashboard, name='dashboard'),
    path('workspace/create/', views.create_workspace, name='workspace-create'),
    path('users/create/', views.create_participant, name='user-create'),
    path('users/attach/', views.attach_existing_participant, name='user-attach'),
    path('participants/', views.participants, name='participants'),
    path('participants/<int:user_id>/edit/', views.update_participant, name='participant-update'),
    path('participants/<int:user_id>/delete/', views.delete_participant, name='participant-delete'),
    path('training/schedules/', views.training_schedules, name='training-schedules'),
    path('notifications/', views.notifications, name='notifications'),
    path('notifications/<int:notification_id>/open/', views.open_training_notification, name='notification-open'),
    path('notifications/<str:kind>/<int:notification_id>/open/', views.open_notification, name='notification-open-generic'),
    path('teams/create/', views.create_team, name='team-create'),
    path('teams/<int:team_id>/edit/', views.edit_team, name='team-edit'),
    path('teams/<int:team_id>/join-code/reset/', views.reset_team_join_code, name='team-join-code-reset'),
    path('leaderboard/reset-weekly/', views.reset_weekly_leaderboard, name='leaderboard-reset-weekly'),
    path('sections/<slug:slug>/', views.section, name='section'),
]
