"""The EN | RU button: every piece of text that depends on the language, in both languages.

Like ``test_app_callbacks`` these go through Dash's real HTTP endpoint, so they cover callback
registration (a wrong output id fails here) as well as the wording.  The language is the last
input of each callback; tests that do not mention it get the default, English.
"""
import json
import os

import pytest

from family_tree.app import create_app
from family_tree.graph_builder import build_elements, lifespan_text
from family_tree.names import NameBook
from family_tree.selection import branch_label, fresh, note_text, reduce
from family_tree.validator import issue_texts
from tests.conftest import SAMPLE_GED, SAMPLE_PLACES, _parse_string

SAMPLE_NAMES = os.path.join(os.path.dirname(SAMPLE_GED), 'sample_names_ru.json')


def sel(**kw):
    return fresh(**kw)


@pytest.fixture(scope='module')
def ru_app():
    """The sample family with its Russian names file, as ``family-tree demo`` serves it."""
    return create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='', names=SAMPLE_NAMES)


@pytest.fixture(scope='module')
def call(ru_app):
    """``call(output, inputs, changed, state)`` against *ru_app* (missing inputs are None)."""
    client = ru_app.server.test_client()
    client.get('/')
    deps = client.get('/_dash-dependencies').get_json()

    def _call(output, inputs, changed, state=None):
        dep = next(d for d in deps if output in d['output'])
        outs = [{'id': o.rsplit('.', 1)[0], 'property': o.rsplit('.', 1)[1]}
                for o in dep['output'].strip('.').split('...') if o]
        inputs = [*inputs, *[None] * (len(dep['inputs']) - len(inputs))]
        body = {'output': dep['output'], 'outputs': outs if len(outs) > 1 else outs[0],
                'inputs': [{'id': i['id'], 'property': i['property'], 'value': v}
                           for i, v in zip(dep['inputs'], inputs, strict=True)],
                'changedPropIds': [changed]}
        if dep.get('state'):
            state = [*(state or []), *[None] * (len(dep['state']) - len(state or []))]
            body['state'] = [{'id': s['id'], 'property': s['property'], 'value': v}
                             for s, v in zip(dep['state'], state, strict=True)]
        resp = client.post('/_dash-update-component', json=body)
        assert resp.status_code in (200, 204), resp.get_data(as_text=True)[:300]
        return (resp.get_json(silent=True) or {}).get('response')

    return _call


@pytest.fixture(scope='module')
def pid(ru_app):
    by_name = {n: i for i, n in ru_app.family_data.names.items()}
    return lambda name: by_name[name]


def text(node) -> str:
    return json.dumps(node, ensure_ascii=False)


# ── layout and the button ────────────────────────────────────────────────

def test_layout_has_the_language_store_and_both_buttons(ru_app):
    layout = text(ru_app.server.test_client().get('/_dash-layout').get_json())
    for needle in ('"id": "lang"', '"storage_type": "local"', '"id": "lang-en-btn"', '"id": "lang-ru-btn"'):
        assert needle in layout
    assert '"children": "EN"' in layout and '"children": "RU"' in layout


def test_page_starts_in_english_by_default(ru_app):
    layout = text(ru_app.server.test_client().get('/_dash-layout').get_json())
    assert 'Search by name…' in layout and 'Поиск по имени' not in layout


def test_default_lang_environment_variable_sets_the_first_paint(monkeypatch):
    monkeypatch.setenv('DEFAULT_LANG', 'ru')
    app = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='', names=SAMPLE_NAMES)
    layout = text(app.server.test_client().get('/_dash-layout').get_json())
    assert 'Поиск по имени' in layout and '"data": "ru"' in layout


def test_the_buttons_write_the_language(call):
    assert call('lang.data', [None, 1], 'lang-ru-btn.n_clicks')['lang']['data'] == 'ru'
    assert call('lang.data', [1, None], 'lang-en-btn.n_clicks')['lang']['data'] == 'en'


def test_page_load_without_a_choice_does_nothing_odd(call):
    out = call('lang.data', [None, None], 'lang.data')           # neither button
    assert out is None                                           # PreventUpdate: 204, no body


# ── fixed labels ─────────────────────────────────────────────────────────

def test_switching_to_russian_rewrites_every_fixed_label(call):
    out = call('sidebar-counts.children', ['ru'], 'lang.data')
    assert out['sidebar-counts']['children'] == '25 человек · 8 семей'
    assert out['sidebar-title']['children'] == 'Семейное древо'
    assert out['search-input']['placeholder'] == 'Поиск по имени…'
    assert out['reset-btn']['children'] == 'Сбросить вид'
    assert (out['tab-tree']['label'], out['tab-timeline']['label'], out['tab-map']['label']) \
        == ('Древо', 'Хронология', 'Карта')
    assert out['add-descendants-btn']['children'] == 'Все потомки'
    assert out['branch-desc-btn']['children'] == '↓ потомки'
    assert out['legend-female']['children'] == 'Женщина'
    assert 'Пустые маркеры' in out['timeline-note']['children']


def test_switching_back_to_english_restores_the_original_text(call):
    out = call('sidebar-counts.children', ['en'], 'lang.data')
    assert out['sidebar-counts']['children'] == '25 people · 8 families'
    assert out['sidebar-title']['children'] == 'Family Tree'
    assert out['search-input']['placeholder'] == 'Search by name…'
    assert out['tab-timeline']['label'] == 'Timeline'
    assert out['timeline-note']['children'].startswith('Hollow markers')


def test_the_active_language_button_is_highlighted(call):
    ru = call('sidebar-counts.children', ['ru'], 'lang.data')
    assert (ru['lang-ru-btn']['active'], ru['lang-ru-btn']['outline']) == (True, False)
    assert (ru['lang-en-btn']['active'], ru['lang-en-btn']['outline']) == (False, True)
    en = call('sidebar-counts.children', ['en'], 'lang.data')
    assert en['lang-en-btn']['active'] is True and en['lang-ru-btn']['active'] is False


def test_an_unknown_stored_language_falls_back_to_english(call):
    out = call('sidebar-counts.children', ['klingon'], 'lang.data')
    assert out['reset-btn']['children'] == 'Reset View'


def test_the_issues_panel_is_reworded(call):
    ru = text(call('sidebar-counts.children', ['ru'], 'lang.data')['issues-panel']['children'])
    assert 'Проблемы в данных' in ru and 'Ранний брак' in ru and 'Early marriage' not in ru
    en = text(call('sidebar-counts.children', ['en'], 'lang.data')['issues-panel']['children'])
    assert 'Data Issues' in en and 'Early marriage' in en


def test_issue_text_uses_the_names_of_the_chosen_language(ru_app, pid):
    """Both the person and the child named inside the sentence follow the language."""
    from family_tree.validator import Issue
    d = ru_app.family_data
    parent, child = pid('Jakub Kowal'), pid('Samuel Kowal')
    issue = Issue('Parent too young', parent, 'Jakub Kowal', 'Age 9 when Samuel Kowal born (1900)', 'error',
                  key='parent_too_young', params={'n': 9, 'age': 9, 'child_id': child, 'year': 1900})
    kind, desc, name = issue_texts(issue, 'ru', d.names_for('ru'))
    assert kind == 'Слишком молодой родитель' and name == 'Якуб Ковал'
    assert desc == 'Возраст 9 к рождению ребёнка: Сэмюэл Ковал (1900)'
    assert issue_texts(issue, 'en', d.names_for('en')) == (
        'Parent too young', 'Age 9 when Samuel Kowal born (1900)', 'Jakub Kowal')


def test_the_real_issues_of_the_sample_render_in_both_languages(ru_app):
    d = ru_app.family_data
    assert d.issues
    for issue in d.issues:
        assert issue.key
        for lang in ('en', 'ru'):
            kind, desc, name = issue_texts(issue, lang, d.names_for(lang))
            assert kind and desc and name and '{' not in desc
        en = issue_texts(issue, 'en', d.names_for('en'))
        assert en[:2] == (issue.kind, issue.description)                  # the key form reproduces the text


def test_excessive_lifespan_uses_the_russian_plural_of_years(ru_app):
    from family_tree.validator import Issue
    def desc(age):
        i = Issue('Excessive lifespan', '@I1@', 'x', '', 'warning', key='excessive_lifespan',
                  params={'n': age, 'age': age, 'birth': 1800, 'death': 1800 + age})
        return issue_texts(i, 'ru', {})[1]
    assert 'лет' in desc(125) and 'год (' in desc(121) and 'года' in desc(122)


def test_an_issue_without_a_key_keeps_its_text(ru_app):
    from family_tree.validator import Issue
    old = Issue('Odd', '@I1@', 'Jakub Kowal', 'Something', 'warning')
    assert issue_texts(old, 'ru', {}) == ('Odd', 'Something', 'Jakub Kowal')


# ── names ────────────────────────────────────────────────────────────────

def test_every_node_carries_both_names(ru_app, pid):
    jakub = ru_app.family_data.person_data[pid('Jakub Kowal')]
    assert jakub['label'] == jakub['label_en'] == 'Jakub\nKowal\n1880 – 1951'
    assert jakub['label_ru'] == 'Якуб\nКовал\n1880 – 1951'
    assert jakub['full_name'] == 'Jakub Kowal' and jakub['full_name_ru'] == 'Якуб Ковал'


def test_names_by_language(ru_app, pid):
    d = ru_app.family_data
    assert d.names_for('en')[pid('Rivka Berg')] == 'Rivka Berg'
    assert d.names_for('ru')[pid('Rivka Berg')] == 'Ривка Берг'
    assert d.names_for('xx') == d.names                                   # unknown language -> English
    assert len(d.names_for('ru')) == 25


def test_lifespan_wording():
    assert lifespan_text(1880, None, 'en') == 'b. 1880' and lifespan_text(1880, None, 'ru') == 'р. 1880'
    assert lifespan_text(None, 1951, 'ru') == 'ум. 1951'
    assert lifespan_text(1880, 1951, 'ru') == '1880 – 1951' and lifespan_text(None, None, 'ru') == '?'


def test_a_nameless_person_gets_a_translated_label():
    inds, fams = _parse_string('0 @I1@ INDI\n1 SEX M\n0 TRLR\n')
    node = build_elements(inds, fams, {'@I1@': 0})[0]['data']
    assert node['label_en'] == 'Unknown' and node['label_ru'] == 'Неизвестно'
    assert node['full_name_ru'] == 'Неизвестно'


def test_maiden_name_in_russian():
    inds, fams = _parse_string('0 @I1@ INDI\n1 NAME Rivka /Kowal/\n1 _MARNM Berg\n0 TRLR\n')
    node = build_elements(inds, fams, {'@I1@': 0}, names=NameBook(surnames={'Berg': 'Берг'}))[0]['data']
    assert node['full_name'] == 'Rivka Kowal (née Berg)'
    assert node['full_name_ru'] == 'Ривка Ковал (урожд. Берг)' and node['maiden_name_ru'] == 'Берг'


def test_a_names_file_given_to_create_app_is_used(tmp_path):
    path = tmp_path / 'n.json'
    path.write_text(json.dumps({'given': {'Jakub': 'Яков'}}), encoding='utf-8')
    app = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='', names=str(path))
    jakub = next(d for d in app.family_data.person_data.values() if d['full_name'] == 'Jakub Kowal')
    assert jakub['full_name_ru'] == 'Яков Ковал'


def test_without_a_names_file_names_are_still_shown_in_russian():
    app = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='')
    jakub = next(d for d in app.family_data.person_data.values() if d['full_name'] == 'Jakub Kowal')
    assert jakub['full_name_ru'] == 'Якуб Ковал'                          # the transliteration draft


def test_names_file_environment_variable(monkeypatch, tmp_path):
    path = tmp_path / 'n.json'
    path.write_text(json.dumps({'given': {'Jakub': 'Яков'}}), encoding='utf-8')
    monkeypatch.setenv('NAMES_FILE', str(path))
    app = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='')
    assert 'Яков Ковал' in app.family_data.names_for('ru').values()


# ── search ───────────────────────────────────────────────────────────────

def _search(call, query, lang, data):
    return call('search-results-panel.children', [None, query, None], 'search-input.value',
                [data.elements, lang])


def test_search_finds_a_person_by_their_russian_name(call, ru_app):
    out = _search(call, 'ковал', 'ru', ru_app.family_data)
    panel = text(out['search-results-panel']['children'])
    assert 'Якуб Ковал' in panel and 'Jakub' not in panel               # shown in Russian
    assert 'совпадений' in panel or 'совпадения' in panel
    assert len(out['family-graph']['stylesheet']) > 5                    # the matches are highlighted


def test_search_finds_the_same_person_by_their_latin_name_in_russian_mode(call, ru_app):
    panel = text(_search(call, 'Jakub', 'ru', ru_app.family_data)['search-results-panel']['children'])
    assert 'Якуб Ковал' in panel and '1 совпадение' in panel


def test_search_is_case_and_yo_insensitive(call, ru_app):
    assert 'Эстер Ковал' in text(_search(call, 'ЭСТЕР', 'ru', ru_app.family_data)['search-results-panel'])
    assert 'Esther Kowal' in text(_search(call, 'эстер', 'en', ru_app.family_data)['search-results-panel'])


def test_english_search_is_unchanged(call, ru_app):
    panel = text(_search(call, 'jakub', 'en', ru_app.family_data)['search-results-panel']['children'])
    assert 'Jakub Kowal' in panel and '1 match — click to navigate' in panel and 'b. 1880' not in panel


def test_search_with_no_match_says_so_in_the_language(call, ru_app):
    ru = text(_search(call, 'zzzz', 'ru', ru_app.family_data)['search-results-panel'])
    assert 'Ничего не найдено по запросу «zzzz»' in ru
    en = text(_search(call, 'zzzz', 'en', ru_app.family_data)['search-results-panel'])
    assert 'No results for \\"zzzz\\"' in en


def test_switching_language_rewords_an_open_search_without_touching_the_highlight(call, ru_app):
    out = call('search-results-panel.children@', ['ru'], 'lang.data', ['kowal', ru_app.family_data.elements])
    assert 'Якуб Ковал' in text(out['search-results-panel']) and 'family-graph' not in out
    assert call('search-results-panel.children@', ['ru'], 'lang.data', ['', ru_app.family_data.elements]) is None


# ── person panel and selection ───────────────────────────────────────────

def test_person_card_in_russian(call, pid):
    j = pid('Jakub Kowal')
    out = call('info-panel.children', [sel(people=[j], focus=j, filter_place='Brooklyn, New York, USA'), 'ru'],
               'lang.data')
    panel = text(out['info-panel']['children'])
    assert 'Якуб Ковал' in panel and 'Мужчина' in panel and '1880 – 1951' in panel
    assert 'Рождение:' in panel and 'ок. 1880' in panel and 'Warsaw, Poland' in panel   # date reworded, place kept
    assert 'Смерть:' in panel and 'Записано здесь' in panel and 'Ривка Берг' in panel
    assert 'записанных события' in panel or 'записанных событий' in panel
    assert out['filter-text']['children'] == 'Фильтр по месту: Brooklyn, New York, USA'
    assert 'Born:' not in panel and 'Recorded here' not in panel


def test_person_card_in_english_is_unchanged(call, pid):
    j = pid('Jakub Kowal')
    panel = text(call('info-panel.children', [sel(people=[j], focus=j), 'en'], 'lang.data')['info-panel']['children'])
    assert 'Born:' in panel and 'ABT 1880 Warsaw, Poland' in panel and 'Male' in panel


def test_empty_panel_prompt_in_russian(call):
    out = call('info-panel.children', [sel(), 'ru'], 'lang.data')
    assert 'Нажмите на человека' in text(out['info-panel']['children'])


def test_selection_list_in_russian(call, pid):
    j, r = pid('Jakub Kowal'), pid('Rivka Berg')
    out = call('selection-list.children', [sel(people=[j, r], focus=j), 'ru'], 'lang.data')
    body = text(out['selection-list']['children'])
    assert 'Выбрано: 2' in body and 'Якуб Ковал' in body and 'Ривка Берг' in body and 'Убрать из выбора' in body


def test_branches_are_named_in_the_chosen_language(call, pid, ru_app):
    from family_tree.relations import Relations
    d = ru_app.family_data
    j = pid('Jakub Kowal')
    state = reduce(sel(people=[j], focus=j), {'type': 'branch_new', 'relation': 'descendants'},
                   Relations(d.individuals, d.families), d.names)
    assert state['branches'][0]['label'] == "Jakub Kowal's descendants"            # English, as stored
    ru = text(call('branch-list.children', [state, 'ru'], 'lang.data')['branch-list']['children'])
    assert 'Потомки: Якуб Ковал' in ru and 'Убрать эту ветвь' in ru
    en = text(call('branch-list.children', [state, 'en'], 'lang.data')['branch-list']['children'])
    assert "Jakub Kowal's descendants" in en


def test_the_second_branch_for_the_same_person_is_numbered(pid, ru_app):
    from family_tree.relations import Relations
    d = ru_app.family_data
    j = pid('Jakub Kowal')
    rel = Relations(d.individuals, d.families)
    one = reduce(sel(people=[j], focus=j), {'type': 'branch_new', 'relation': 'descendants'}, rel, d.names)
    two = reduce(one, {'type': 'branch_new', 'relation': 'descendants'}, rel, d.names)
    labels = [branch_label(b, d.names_for('ru'), 'ru') for b in two['branches']]
    assert labels == ['Потомки: Якуб Ковал', 'Потомки: Якуб Ковал (2)']
    assert [b['label'] for b in two['branches']] == ["Jakub Kowal's descendants", "Jakub Kowal's descendants (2)"]
    assert branch_label(two['branches'][1], d.names, 'en') == "Jakub Kowal's descendants (2)"


def test_ancestor_branch_label_in_russian(pid, ru_app):
    d = ru_app.family_data
    b = {'id': 'b1', 'label': 'x', 'people': [], 'focus': pid('Rivka Berg'), 'relation': 'ancestors', 'n': 1}
    assert branch_label(b, d.names_for('ru'), 'ru') == 'Предки: Ривка Берг'


def test_a_branch_stored_before_the_switch_existed_keeps_its_label():
    assert branch_label({'id': 'b1', 'label': "Old's descendants", 'people': []}, {}, 'ru') == "Old's descendants"


def test_notes_are_worded_in_the_chosen_language(monkeypatch, pid, ru_app):
    from family_tree import selection
    from family_tree.relations import Relations
    d = ru_app.family_data
    monkeypatch.setattr(selection, 'MAX_PEOPLE', 3)
    j = pid('Jakub Kowal')
    state = reduce(sel(people=[j], focus=j), {'type': 'add', 'relation': 'descendants'},
                   Relations(d.individuals, d.families), d.names)
    assert state['note'].startswith('Showing the first 3 of ')               # English text, as before
    assert note_text(state, 'en') == state['note']
    assert note_text(state, 'ru').startswith('Показаны первые 3 из ')
    assert state['note_key'] == 'note.capped'
    only_text = {**sel(), 'note': 'Stored by an older version'}
    assert note_text(only_text, 'ru') == 'Stored by an older version'


def test_the_branch_limit_note_in_russian(pid, ru_app):
    from family_tree.relations import Relations
    d = ru_app.family_data
    rel = Relations(d.individuals, d.families)
    state = sel(people=[pid('Jakub Kowal')], focus=pid('Jakub Kowal'))
    for _ in range(7):
        state = reduce(state, {'type': 'branch_new', 'relation': 'descendants'}, rel, d.names)
    assert note_text(state, 'ru') == 'Можно сравнивать не более 6 ветвей.'
    assert note_text(state, 'en') == 'At most 6 branches can be compared.'


def test_selection_note_renders_in_russian(call):
    state = sel(note='x', note_key='note.max_branches', note_params={'max': 6})
    out = call('selection-list.children', [state, 'ru'], 'lang.data')
    assert 'Можно сравнивать не более 6 ветвей.' in text(out['selection-list']['children'])


# ── year label, buttons, figures ─────────────────────────────────────────

def test_year_label_in_both_languages(call, ru_app):
    lo, hi = ru_app.family_data.year_bounds
    assert call('year-label.children', [[lo, hi], 'ru'], 'lang.data')['year-label']['children'].endswith('(все)')
    assert call('year-label.children', [[lo, hi], 'en'], 'lang.data')['year-label']['children'].endswith('(all)')
    assert call('year-label.children', [[1900, 1950], 'ru'], 'lang.data')['year-label']['children'] == '1900 – 1950'


def test_family_button_in_russian(call):
    assert call('family-mode-btn.children', [sel(), 'ru'], 'lang.data')['family-mode-btn']['children'] \
        == 'Показать миграцию всей семьи'
    assert call('family-mode-btn.children', [sel(family_mode=True), 'ru'], 'lang.data')['family-mode-btn']['children'] \
        == 'Назад к выбранному человеку'


def _fig(out, key):
    return out[key]['figure']


def test_timeline_in_russian(call, pid):
    j = pid('Jakub Kowal')
    fig = _fig(call('timeline-graph.figure', [sel(people=[j], focus=j), 'ru'], 'lang.data'), 'timeline-graph')
    assert fig['layout']['xaxis']['title']['text'] == 'Год'
    rows = {y for t in fig['data'] for y in (t.get('y') or [])}
    assert rows == {'Якуб Ковал'}
    hover = ' '.join(h for t in fig['data'] for h in (t.get('hovertext') or []))
    assert 'Якуб Ковал' in hover and 'Рождение' in hover and 'Проживание' in hover and 'ок. 1880' in hover
    assert 'Born' not in hover and 'Residence' not in hover


def test_timeline_in_english_is_unchanged(call, pid):
    j = pid('Jakub Kowal')
    fig = _fig(call('timeline-graph.figure', [sel(people=[j], focus=j), 'en'], 'lang.data'), 'timeline-graph')
    assert fig['layout']['xaxis']['title']['text'] == 'Year'
    assert 'ABT 1880' in ' '.join(h for t in fig['data'] for h in (t.get('hovertext') or []))


def test_timeline_messages_in_russian(call, pid):
    empty = _fig(call('timeline-graph.figure', [sel(), 'ru'], 'lang.data'), 'timeline-graph')
    assert 'Выберите человека' in empty['layout']['annotations'][0]['text']
    j = pid('Jakub Kowal')
    ranged = _fig(call('timeline-graph.figure', [sel(people=[j], focus=j, years=[1925, 1945]), 'ru'], 'lang.data'),
                  'timeline-graph')
    assert 'события без даты скрыты' in ranged['layout']['annotations'][0]['text']
    none = _fig(call('timeline-graph.figure', [sel(people=[j], focus=j, years=[1700, 1701]), 'ru'], 'lang.data'),
                'timeline-graph')
    assert 'Нет датированных событий между 1700 и 1701' in none['layout']['annotations'][0]['text']


def test_family_timeline_in_russian(call):
    fig = _fig(call('timeline-graph.figure', [sel(family_mode=True), 'ru'], 'lang.data'), 'timeline-graph')
    assert 'цвет = страна' in fig['layout']['title']['text'] and fig['layout']['xaxis']['title']['text'] == 'Год'
    assert any(t.get('name') for t in fig['data'])


def test_map_in_russian(call, pid):
    j = pid('Jakub Kowal')
    fig = _fig(call('map-graph.figure', [sel(people=[j], focus=j), 'ru'], 'lang.data'), 'map-graph')
    labels = ' '.join(lab for t in fig['data'] if t.get('mode') == 'markers+text' for lab in t['text'])
    assert 'Рождение' in labels or 'Смерть' in labels
    assert 'Born' not in labels and 'Died' not in labels
    hover = ' '.join(h for t in fig['data'] for h in (t.get('hovertext') or []))
    assert 'Якуб Ковал' in hover


def test_map_empty_state_in_russian(call):
    fig = _fig(call('map-graph.figure', [sel(), 'ru'], 'lang.data'), 'map-graph')
    assert 'Выберите человека' in fig['layout']['annotations'][0]['text']


def test_family_map_in_russian(call):
    fig = _fig(call('map-graph.figure', [sel(family_mode=True), 'ru'], 'lang.data'), 'map-graph')
    note = fig['layout']['annotations'][0]['text']
    assert 'человек' in note and 'маршрут' in note and 'толще линия = больше людей' in note
    assert 'people' not in note and 'routes' not in note


def test_family_map_branch_legend_uses_russian_branch_names(call, pid, ru_app):
    from family_tree.relations import Relations
    d = ru_app.family_data
    rel = Relations(d.individuals, d.families)
    state = sel(people=[pid('Jakub Kowal')], focus=pid('Jakub Kowal'))
    state = reduce(state, {'type': 'branch_new', 'relation': 'descendants'}, rel, d.names)
    state = reduce(state, {'type': 'select', 'pid': pid('Thomas Doyle')}, rel, d.names)
    state = reduce(state, {'type': 'branch_new', 'relation': 'descendants'}, rel, d.names)
    fig = _fig(call('timeline-graph.figure', [state, 'ru'], 'lang.data'), 'timeline-graph')
    legend = {t['name'] for t in fig['data'] if t.get('showlegend')}
    assert legend == {'Потомки: Якуб Ковал', 'Потомки: Томас Дойл'}


def test_place_roster_dates_are_worded_in_russian(call, pid):
    out = call('info-panel.children', [sel(filter_place='Brooklyn, New York, USA'), 'ru'], 'lang.data')
    roster = text(out['info-panel']['children'])
    assert 'Проживание' in roster and 'Residence' not in roster
