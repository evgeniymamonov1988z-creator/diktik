"""Build-time edition and demo watermark for recognized phrases.

DEMO_EDITION is changed to False only by the full-edition build before compilation.
No trial dates, activation files or keys are used.
"""
DEMO_EDITION = True
WATERMARK_TEXTS = {'ru': '[Диктик — ДЕМО]', 'en': '[VoiceNote — DEMO]'}


def watermark_text(language='ru'):
    return WATERMARK_TEXTS['en' if str(language).lower().startswith('en') else 'ru']


def mark_text(text, language='ru'):
    """Append the demo watermark to one recognized phrase (also copied text)."""
    text = (text or '').strip()
    if not text:
        return text
    wm = watermark_text(language)
    if text.endswith(wm):
        return text
    return text + ' ' + wm
