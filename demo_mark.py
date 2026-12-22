"""Build-time edition and demo copy protection.

DEMO_EDITION is changed to False only by the full-edition build before compilation.
No trial dates, activation files or keys are used.
"""
DEMO_EDITION = True

COPY_BLOCKED_TEXTS = {
    'ru': 'Скопировать и вставить в демо-версии отключено',
    'en': 'Copy and paste is disabled in the demo version',
}


def copy_blocked_text(language='ru'):
    return COPY_BLOCKED_TEXTS['en' if str(language).lower().startswith('en') else 'ru']
