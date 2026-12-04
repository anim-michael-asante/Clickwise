from datetime import date, timedelta


STATS = {
    'participants': 38,
    'participants_added': 12,
    'scenarios': 24,
    'phishing_scenarios': 14,
    'legitimate_scenarios': 10,
    'rounds': 412,
    'correct': 301,
    'missed': 111,
    'seats_used': 38,
    'seat_limit': 50,
}

SCENARIOS = [
    {'title': 'MoMo wrong-transfer alert', 'category': 'Mobile money', 'kind': 'phishing', 'status': 'Live', 'avg_time': '38s', 'attempts': 186, 'icon': 'smartphone'},
    {'title': 'Courier customs fee', 'category': 'Delivery', 'kind': 'phishing', 'status': 'Live', 'avg_time': '41s', 'attempts': 174, 'icon': 'package'},
    {'title': 'Password expiry notice', 'category': 'IT helpdesk', 'kind': 'phishing', 'status': 'Live', 'avg_time': '52s', 'attempts': 203, 'icon': 'key-round'},
    {'title': 'November payslips available', 'category': 'HR', 'kind': 'legitimate', 'status': 'Live', 'avg_time': '29s', 'attempts': 158, 'icon': 'receipt-text'},
    {'title': 'Order shipped confirmation', 'category': 'Shopping', 'kind': 'legitimate', 'status': 'Review', 'avg_time': '33s', 'attempts': 121, 'icon': 'truck'},
    {'title': 'MFA approval prompt', 'category': 'Identity', 'kind': 'phishing', 'status': 'Draft', 'avg_time': '—', 'attempts': 0, 'icon': 'shield-check'},
]

RECENTLY_ACTIVE = [
    {'name': 'Kwame Mensah', 'team': 'Finance', 'round': 'Round 14', 'score': '8/10'},
    {'name': 'Ama Boateng', 'team': 'HR', 'round': 'Round 14', 'score': '9/10'},
    {'name': 'Yaw Owusu', 'team': 'IT', 'round': 'Round 13', 'score': '7/10'},
    {'name': 'Efua Darko', 'team': 'Sales', 'round': 'Round 13', 'score': '10/10'},
]

MISSED_FLAGS = [
    {'label': 'Sender domain', 'value': 35, 'color': 'teal'},
    {'label': 'Link mismatch', 'value': 25, 'color': 'sky'},
    {'label': 'Urgency', 'value': 20, 'color': 'amethyst'},
    {'label': 'Greeting', 'value': 10, 'color': 'scarlet'},
    {'label': 'Attachment', 'value': 10, 'color': 'green'},
]

PARTICIPATION_MONTH = [18, 22, 20, 27, 25, 31, 28, 34, 39, 36, 44, 42, 48, 52, 45, 57, 61, 55, 63, 70, 66, 73, 68, 77, 82, 75, 84, 89, 86, 94]


def participation_series(today=None):
    today = today or date.today()
    month = [
        {'label': f"{(today - timedelta(days=days_ago)).strftime('%b')} {(today - timedelta(days=days_ago)).day}", 'value': value}
        for days_ago, value in reversed(list(enumerate(PARTICIPATION_MONTH)))
    ]
    return {'weekly': month[-7:], 'monthly': month}


SECTION_DETAILS = {
    'reports': ('Reports', 'Explore team performance and see where more phishing practice can help.'),
    'scenarios': ('Scenarios', 'Create and review the email examples used in Spot the Phish.'),
    'participants': ('Participants', 'Invite people and organize them into teams.'),
    'campaigns': ('Campaigns', 'Prepare a future live email campaign for your organization.'),
    'library': ('Learning library', 'Browse short lessons that help people pause and spot red flags.'),
    'settings': ('Settings', 'Manage organization preferences and your workspace.'),
    'support': ('Support', 'Get help with your Clickwise workspace.'),
    'plan': ('Free plan', 'Review your current plan and workspace seat limit.'),
}
