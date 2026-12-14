"""Editable, role-keyed onboarding copy and page targets."""

TOUR_VERSION = '2026-02'

PARTICIPANT_STEPS = [
    {
        'kind': 'welcome', 'page': 'home', 'title': 'Welcome to Clickwise',
        'text': 'Clickwise helps you practise spotting suspicious messages and build safer everyday habits.',
    },
    {
        'page': 'home', 'target': 'home', 'title': 'Your practice space',
        'text': 'Check your progress, find your next activity, and pick up where you left off.',
    },
    {
        'page': 'home', 'target': 'points', 'title': 'Points and streak',
        'text': 'Earn points with correct answers. Your streak counts the days you practise—every small step helps.',
    },
    {
        'page': 'learn', 'target': 'nav-learn', 'title': 'Learn at your pace',
        'text': 'Explore learning paths and 30 Email Safety Labs, with 10 each at Easy, Medium, and Hard. Start with a short lesson or try a lab.',
    },
    {
        'page': 'play', 'target': 'play', 'title': 'Practice rounds',
        'text': 'Practice rounds help you read fictional messages carefully. Join a team first to unlock them.',
    },
    {
        'page': 'league', 'target': 'league', 'title': 'Your team league',
        'text': 'See your team’s weekly and all-time leaderboard. Points come from correct answers.',
    },
    {
        'page': 'home', 'target': 'team-code', 'when': 'no_team',
        'title': 'Join your team',
        'text': 'Have a team code? Enter it here to join your team and unlock practice rounds.',
    },
    {
        'kind': 'finish', 'page': 'home', 'title': 'You’re ready to begin',
        'text': 'Take your time, trust your checks, and keep learning.',
        'cta': 'Start my first lab',
    },
]

ADMIN_STEPS = [
    {
        'kind': 'welcome', 'page': 'dashboard', 'title': 'Welcome to Clickwise',
        'text': 'This workspace helps your team build practical habits for recognising suspicious messages.',
    },
    {
        'page': 'dashboard', 'target': 'admin-dashboard', 'title': 'Workspace overview',
        'text': 'Your dashboard brings account totals and workspace tools together. Workspace summaries appear after a workspace is set up.',
    },
    {
        'page': 'dashboard', 'target': 'admin-participants', 'title': 'Participants',
        'text': 'Add participants, organize teams, and manage join codes from the workspace tools.',
    },
    {
        'page': 'dashboard', 'target': 'admin-teams', 'title': 'Teams and join codes',
        'text': 'Create teams and share their join codes so participants can unlock practice rounds.',
    },
    {
        'page': 'dashboard', 'target': 'admin-library', 'when': 'superuser',
        'title': 'Learning library',
        'text': 'Review learning paths and Email Safety Labs in the learning library.',
    },
    {
        'kind': 'finish', 'page': 'dashboard', 'title': 'Your workspace is ready',
        'text': 'Explore the dashboard whenever you need a hand.',
        'cta': 'Go to dashboard',
    },
]


def tour_steps(user, has_team=False):
    """Return safe-to-serialize steps, omitting unavailable destinations."""
    is_admin = user.is_staff
    configured = ADMIN_STEPS if is_admin else PARTICIPANT_STEPS
    result = []
    for source in configured:
        condition = source.get('when')
        if condition == 'no_team' and has_team:
            continue
        if condition == 'superuser' and not user.is_superuser:
            continue
        result.append({key: value for key, value in source.items() if key != 'when'})
    return result
