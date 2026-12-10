"""The string catalogue, plural rules and date wording."""
import os
import re

import pytest

from family_tree import i18n
from family_tree.events import EVENT_LABELS, event_label, localize_events
from family_tree.i18n import display_date, plural_form, t
from family_tree.layout import STATIC_LABELS
from family_tree.translations import EN, RU

PKG = os.path.join(os.path.dirname(__file__), '..', 'family_tree')


# ── the catalogue itself ─────────────────────────────────────────────────

def _forms(value):
    return value.values() if isinstance(value, dict) else [value]


def _placeholders(value):
    return {frozenset(re.findall(r'{(\w+)}', form)) for form in _forms(value)}


def test_every_key_exists_in_both_languages():
    assert set(EN) == set(RU)


@pytest.mark.parametrize('key', sorted(EN))
def test_translations_use_the_same_placeholders(key):
    """A Russian string must not drop or invent a {placeholder} (it would crash or go blank)."""
    assert _placeholders(EN[key]) == _placeholders(RU[key]), key


@pytest.mark.parametrize('key', [k for k, v in RU.items() if isinstance(v, dict)])
def test_russian_plural_entries_have_all_three_forms(key):
    assert set(RU[key]) == {'one', 'few', 'many'}, key


def test_no_russian_string_is_left_in_english():
    """Catches a copy-pasted English value; words legitimately shared are listed."""
    shared = {'app.title', 'unknown', 'legend.unknown', 'country.unknown'}
    same = [k for k in EN if EN[k] == RU[k] and k not in shared and not str(EN[k]).startswith('{')]
    assert same == []


def test_every_key_used_in_the_code_exists():
    """Static ``t('some.key', ...)`` calls anywhere in the package must be in the catalogue."""
    used = set()
    for name in os.listdir(PKG):
        if name.endswith('.py') and name not in ('translations.py',):
            text = open(os.path.join(PKG, name), encoding='utf-8').read()
            used |= set(re.findall(r"""\bt\(\s*['"]([A-Za-z_.]+)['"]""", text))
    assert used, 'the scan found nothing: the pattern is stale'
    used |= {key for _cid, _prop, key in STATIC_LABELS}
    assert not [k for k in used if k not in EN], sorted(k for k in used if k not in EN)


def test_dynamic_keys_exist():
    for tag in EVENT_LABELS:
        assert f'event.{tag}' in EN
    issue_keys = set(re.findall(r"key='(\w+)'", open(os.path.join(PKG, 'validator.py')).read()))
    assert len(issue_keys) == 6
    for key in issue_keys:
        assert f'issue.{key}' in EN and f'issue.{key}.desc' in EN
    assert 'branch.descendants' in EN and 'branch.ancestors' in EN


def test_english_labels_match_the_original_event_names():
    assert {k: EN[f'event.{k}'] for k in EVENT_LABELS} == EVENT_LABELS


# ── plural rules ─────────────────────────────────────────────────────────

@pytest.mark.parametrize('n, form', [
    (0, 'many'), (1, 'one'), (2, 'few'), (4, 'few'), (5, 'many'), (11, 'many'), (12, 'many'),
    (14, 'many'), (20, 'many'), (21, 'one'), (22, 'few'), (25, 'many'), (101, 'one'), (111, 'many'),
    (112, 'many'), (121, 'one'),
])
def test_russian_plural_forms(n, form):
    assert plural_form(n, 'ru') == form


def test_english_plural_forms():
    assert [plural_form(n, 'en') for n in (0, 1, 2)] == ['many', 'one', 'many']


@pytest.mark.parametrize('n, text', [
    (1, '1 совпадение'), (3, '3 совпадения'), (5, '5 совпадений'), (21, '21 совпадение'), (12, '12 совпадений'),
])
def test_t_picks_the_plural_form(n, text):
    assert t('search.matches', 'ru', n=n).startswith(text)


def test_english_search_header_keeps_its_wording():
    assert t('search.matches', 'en', n=1) == '1 match — click to navigate'
    assert t('search.matches', 'en', n=3) == '3 matches — click to navigate'


# ── t() robustness ───────────────────────────────────────────────────────

def test_t_falls_back_and_never_raises(monkeypatch):
    assert t('no.such.key', 'ru') == 'no.such.key'                       # visible, not fatal
    monkeypatch.setitem(i18n.EN, 'only.en', 'English only')
    assert t('only.en', 'ru') == 'English only'                          # missing Russian -> English
    monkeypatch.setitem(i18n.RU, 'bad', 'needs {missing}')
    assert t('bad', 'ru', other=1) == 'needs {missing}'                  # a bad template must not crash
    assert t('btn.reset', 'xx') == 'Reset View'                          # unknown language -> default


def test_default_language_from_the_environment(monkeypatch):
    monkeypatch.setenv('DEFAULT_LANG', 'ru')
    assert i18n.default_lang() == 'ru' and t('btn.reset', None) == 'Сбросить вид'
    monkeypatch.setenv('DEFAULT_LANG', 'de')
    assert i18n.default_lang() == 'en'
    monkeypatch.delenv('DEFAULT_LANG')
    assert i18n.default_lang() == 'en'


# ── dates ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('raw, ru', [
    ('1880', '1880'),
    ('ABT 1880', 'ок. 1880'),
    ('BEF 1900', 'до 1900'),
    ('AFT 1900', 'после 1900'),
    ('5 MAR 1955', '5 марта 1955'),
    ('MAR 1955', 'март 1955'),
    ('BET 1900 AND 1910', 'между 1900 и 1910'),
    ('FROM 1900 TO 1910', 'с 1900 по 1910'),
    ('ABT 12 DEC 1910', 'ок. 12 декабря 1910'),
    ('', ''),
    ('Easter 1910', 'Easter 1910'),                      # free text passes through untouched
])
def test_display_date_in_russian(raw, ru):
    assert display_date(raw, 'ru') == ru


def test_display_date_in_english_is_the_text_as_written():
    for raw in ('ABT 1880', '5 MAR 1955', 'whenever', ''):
        assert display_date(raw, 'en') == raw


# ── events ───────────────────────────────────────────────────────────────

def _ev(**kw):
    return {'type': 'RESI', 'note': '', 'label': 'Residence', 'date_raw': 'ABT 1930', 'place': 'Leeds', **kw}


def test_event_labels_in_both_languages():
    assert event_label(_ev(), 'en') == 'Residence' and event_label(_ev(), 'ru') == 'Проживание'
    assert event_label(_ev(type='OCCU', note='Baker'), 'ru') == 'Род занятий: Baker'
    assert event_label(_ev(type='EVEN', note='Bar mitzvah'), 'ru') == 'Bar mitzvah'
    assert event_label(_ev(type='XYZ'), 'ru') == 'Xyz'                    # unknown tag: still readable


def test_localize_events_changes_wording_not_data():
    events = {'p': [_ev()]}
    assert localize_events(events, 'en') is events
    out = localize_events(events, 'ru')
    assert out['p'][0]['label'] == 'Проживание' and out['p'][0]['date_raw'] == 'ок. 1930'
    assert events['p'][0]['date_raw'] == 'ABT 1930'                       # the original is untouched
