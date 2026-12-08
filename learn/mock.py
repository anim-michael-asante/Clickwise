"""Presentation-only learning path data. Keep learner state out of this file."""

LEARNING_PATHS = [
    {
        'title': 'Phishing 101', 'slug': 'phishing-101', 'difficulty': 'Easy',
        'description': 'Learn what phishing is and the five signs that give it away.',
        'category': 'Foundations', 'colour': 'blue', 'icon': 'mail-warning',
        'is_new': False, 'progress': None, 'lessons': 6, 'minutes': 20,
    },
    {
        'title': 'Spotting Fake Senders', 'slug': 'spotting-fake-senders', 'difficulty': 'Easy',
        'description': 'Check names, addresses and lookalike domains before you trust a message.',
        'category': 'Email safety', 'colour': 'sky', 'icon': 'scan-search',
        'is_new': False, 'progress': None, 'lessons': 5, 'minutes': 18,
    },
    {
        'title': 'Link and URL Traps', 'slug': 'link-and-url-traps', 'difficulty': 'Intermediate',
        'description': 'Read links properly and spot hidden destinations before you tap.',
        'category': 'Email safety', 'colour': 'purple', 'icon': 'link-2',
        'is_new': False, 'progress': None, 'lessons': 7, 'minutes': 24,
    },
    {
        'title': 'Mobile Money Scams', 'slug': 'mobile-money-scams', 'difficulty': 'Easy',
        'description': 'Fake wrong-transfer alerts, reversal requests and agent tricks.',
        'category': 'Everyday scams', 'colour': 'green', 'icon': 'smartphone',
        'is_new': True, 'progress': None, 'lessons': 5, 'minutes': 16,
    },
    {
        'title': 'Delivery and Courier Scams', 'slug': 'delivery-and-courier-scams', 'difficulty': 'Easy',
        'description': 'Small customs fees, fake tracking pages and parcel pressure.',
        'category': 'Everyday scams', 'colour': 'blue', 'icon': 'truck',
        'is_new': True, 'progress': None, 'lessons': 4, 'minutes': 15,
    },
    {
        'title': 'Workplace Email Threats', 'slug': 'workplace-email-threats', 'difficulty': 'Intermediate',
        'description': 'Fake invoices, executive impersonation and HR notices.',
        'category': 'At work', 'colour': 'purple', 'icon': 'briefcase-business',
        'is_new': False, 'progress': None, 'lessons': 6, 'minutes': 22,
    },
    {
        'title': 'Password and MFA Safety', 'slug': 'password-and-mfa-safety', 'difficulty': 'Intermediate',
        'description': 'Resets, expiry notices and approval-fatigue attacks.',
        'category': 'Account safety', 'colour': 'sky', 'icon': 'key-round',
        'is_new': False, 'progress': None, 'lessons': 5, 'minutes': 18,
    },
    {
        'title': 'WhatsApp and SMS Scams', 'slug': 'whatsapp-and-sms-scams', 'difficulty': 'Easy',
        'description': 'Fake prizes, cloned contacts and urgent requests.',
        'category': 'Everyday scams', 'colour': 'green', 'icon': 'message-circle',
        'is_new': False, 'progress': None, 'lessons': 5, 'minutes': 17,
    },
    {
        'title': 'Fake Job and Scholarship Offers', 'slug': 'fake-job-and-scholarship-offers', 'difficulty': 'Intermediate',
        'description': 'Spot payment-first offers aimed at students and job seekers.',
        'category': 'Everyday scams', 'colour': 'blue', 'icon': 'graduation-cap',
        'is_new': False, 'progress': None, 'lessons': 6, 'minutes': 21,
    },
    {
        'title': 'Attachments and QR Codes', 'slug': 'attachments-and-qr-codes', 'difficulty': 'Hard',
        'description': 'Recognise risky file types and QR links that hide their destination.',
        'category': 'Email safety', 'colour': 'red', 'icon': 'file-warning',
        'is_new': False, 'progress': None, 'lessons': 7, 'minutes': 25,
    },
    {
        'title': 'Reporting Suspicious Messages', 'slug': 'reporting-suspicious-messages', 'difficulty': 'Easy',
        'description': 'Know what to do next and how to report a suspicious message.',
        'category': 'Foundations', 'colour': 'green', 'icon': 'flag-triangle-right',
        'is_new': False, 'progress': None, 'lessons': 4, 'minutes': 14,
    },
    {
        'title': 'Advanced Social Engineering', 'slug': 'advanced-social-engineering', 'difficulty': 'Hard',
        'description': 'Explore pretexting, voice scams and multi-step manipulation.',
        'category': 'Advanced skills', 'colour': 'red', 'icon': 'fingerprint',
        'is_new': False, 'progress': None, 'lessons': 8, 'minutes': 30,
    },
]


def paths_for_page():
    """Return template and JSON-ready paths with status derived from progress."""
    prepared = []
    for path in LEARNING_PATHS:
        item = dict(path)
        progress = item['progress']
        item['status'] = (
            'not-started' if progress is None else
            'completed' if progress >= 100 else
            'in-progress'
        )
        prepared.append(item)
    return prepared
