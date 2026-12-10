"""Interface language: string lookup, plural forms and date wording.

The catalogue lives in :mod:`family_tree.translations` (``EN`` and ``RU`` dicts).  A value is
either a template (``'{n} people'``) or, for messages that depend on a number, a dict of plural
forms (``{'one': ..., 'few': ..., 'many': ...}``) chosen by the ``n`` parameter.

``t`` never raises: a missing Russian string falls back to English, and a missing key shows
the key itself, so an untranslated label is visible rather than fatal.

Dates from the GEDCOM file are never rewritten in the data: :func:`display_date` only changes
how a date is *shown* (``ABT 1880`` -> ``ок. 1880``).
"""
from __future__ import annotations

import os

from .translations import EN, RU

LANGS = ('en', 'ru')
_CATALOGUES = {'en': EN, 'ru': RU}


def default_lang() -> str:
    """``$DEFAULT_LANG`` if it names a supported language, else English."""
    value = (os.environ.get('DEFAULT_LANG') or '').strip().lower()
    return value if value in LANGS else 'en'


def norm_lang(lang: str | None) -> str:
    """A supported language code; anything else (``None`` from a missing Store) is the default."""
    return lang if lang in LANGS else default_lang()


def plural_form(n: int, lang: str) -> str:
    """``'one'`` / ``'few'`` / ``'many'`` for *n* (English only distinguishes one and many).

    Russian: 1, 21, 31... -> one; 2-4, 22-24... -> few; 0, 5-20, 25-30... -> many.
    """
    n = abs(int(n))
    if lang != 'ru':
        return 'one' if n == 1 else 'many'
    if n % 10 == 1 and n % 100 != 11:
        return 'one'
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return 'few'
    return 'many'


def t(key: str, lang: str | None = None, **params) -> str:
    """The text for *key* in *lang*, with ``{params}`` filled in."""
    lang = norm_lang(lang)
    entry = _CATALOGUES[lang].get(key)
    if entry is None:
        entry = EN.get(key, key)
    if isinstance(entry, dict):
        form = plural_form(params.get('n', 0), lang)
        entry = entry.get(form) or entry.get('many') or next(iter(entry.values()))
    try:
        return entry.format(**params) if params else entry
    except (KeyError, IndexError, ValueError):      # a bad template must not take the page down
        return entry


# ── Dates ──────────────────────────────────────────────────────────────────

_MONTHS = ('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC')
_RU_MONTH_GEN = ('января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
                 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря')
_RU_MONTH_NOM = ('январь', 'февраль', 'март', 'апрель', 'май', 'июнь',
                 'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь')
_RU_WORDS = {'ABT': 'ок.', 'EST': 'ок.', 'CIR': 'ок.', 'CAL': 'выч.', 'BEF': 'до', 'AFT': 'после',
             'FROM': 'с', 'TO': 'по', 'BET': 'между', 'AND': 'и', 'INT': ''}


def display_date(raw: str | None, lang: str | None = None) -> str:
    """A GEDCOM date as it should read in *lang*.  English (and anything unrecognised) is
    returned exactly as written."""
    raw = (raw or '').strip()
    if not raw or norm_lang(lang) != 'ru':
        return raw
    out: list[str] = []
    for tok in raw.split():
        up = tok.upper().rstrip('.,')
        if up in _RU_WORDS:
            if _RU_WORDS[up]:
                out.append(_RU_WORDS[up])
        elif up in _MONTHS:
            i = _MONTHS.index(up)
            with_day = bool(out) and out[-1].isdigit() and len(out[-1]) <= 2
            out.append(_RU_MONTH_GEN[i] if with_day else _RU_MONTH_NOM[i])
        else:
            out.append(tok)
    return ' '.join(out)
