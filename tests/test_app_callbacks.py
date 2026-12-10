"""Tests of the Dash app wiring, run against the bundled sample family.

These exercise the real callbacks through Dash's HTTP endpoint, so they cover
the layout, callback registration, and the shared-selection logic that the unit
tests of the figure builders cannot see.
"""
import pytest

from family_tree.selection import fresh


def sel(**kw):
    return fresh(**kw)


EMPTY = fresh()


# ── layout and registration ──────────────────────────────────────────────

def test_layout_is_valid_and_served(sample_app):
    """Dash validates ids on the first request (this once raised DuplicateIdError)."""
    client = sample_app.app.server.test_client()
    assert client.get('/').status_code == 200
    assert client.get('/_dash-layout').status_code == 200


def test_sample_data_loaded(sample_app):
    assert (sample_app.total_people, sample_app.total_families) == (25, 8)
    assert any(i.kind == 'Early marriage' for i in sample_app.issues)   # deliberate demo issue


def test_issue_item_ids_are_unique(sample_app):
    seen = []

    def walk(c):
        cid = getattr(c, 'id', None)
        if isinstance(cid, dict) and cid.get('type') == 'issue-item':
            seen.append(cid['index'])
        for ch in (c.children if isinstance(getattr(c, 'children', None), list) else
                   [getattr(c, 'children', None)]):
            if hasattr(ch, 'children') or hasattr(ch, 'id'):
                walk(ch)
    walk(sample_app.app.layout)
    assert seen and len(seen) == len(set(seen))


# ── tabs / panes ─────────────────────────────────────────────────────────

@pytest.mark.parametrize('active', ['tree', 'timeline', 'map'])
def test_pane_styles_keep_positioning_and_show_only_active(dash_call, active):
    """Returning only visibility/zIndex once dropped position:absolute -> blank tabs."""
    st, out = dash_call('pane-tree.style', [active], 'view-tabs.active_tab')
    assert st == 200
    panes = {k: out[k]['style'] for k in ('pane-tree', 'pane-timeline', 'pane-map')}
    for name, style in panes.items():
        assert style['position'] == 'absolute' and style['bottom'] == 0, name
        shown = name == f'pane-{active}'
        assert style['visibility'] == ('visible' if shown else 'hidden'), name


@pytest.mark.parametrize('active,shown', [('tree', 'none'), ('timeline', 'block'), ('map', 'block')])
def test_family_button_only_on_timeline_and_map(dash_call, active, shown):
    _, out = dash_call('pane-tree.style', [active], 'view-tabs.active_tab')
    assert out['family-mode-btn']['style']['display'] == shown


def test_panel_buttons_switch_tab(dash_call):
    _, out = dash_call('view-tabs.active_tab', [1, None], 'open-timeline-btn.n_clicks')
    assert out['view-tabs']['active_tab'] == 'timeline'
    _, out = dash_call('view-tabs.active_tab', [None, 1], 'open-map-btn.n_clicks')
    assert out['view-tabs']['active_tab'] == 'map'


# ── shared selection (the callback is a thin translator over family_tree.selection) ──

def test_tree_tap_selects_person_and_leaves_family_mode(fire, pid):
    jakub = pid('Jakub Kowal')
    st, new = fire('family-graph.tapNodeData', {'id': jakub},
                   sel(family_mode=True, filter_place='X', years=[1900, 1950]))
    assert st == 200 and new == sel(people=[jakub], focus=jakub, years=[1900, 1950])


def test_family_connector_nodes_are_ignored(fire):
    assert fire('family-graph.tapNodeData', {'id': 'fam_@F1@'})[0] == 204


def test_search_result_click_selects_only_when_clicked(fire, pid):
    maria = pid('Mia Kowal')
    cid = {'index': maria, 'type': 'search-result'}
    st, new = fire((cid, 1))
    assert st == 200 and new == sel(people=[maria], focus=maria)
    assert fire((cid, 0))[0] == 204        # a freshly rendered result list reports n_clicks=0


def test_timeline_click_focuses_person_and_highlights_place_keeping_selection(fire, pid):
    a, b = pid('Jakub Kowal'), pid('Rivka Berg')
    click = {'points': [{'customdata': [b, 'Krakow, Poland', f'{b}:0']}]}
    _, new = fire('timeline-graph.clickData', click, sel(people=[a, b], focus=a))
    assert new['focus'] == b and new['people'] == [a, b]
    assert new['highlight_place'] == 'Krakow, Poland' and new['filter_place'] is None


def test_map_click_sets_filter_and_second_click_clears_it(fire):
    click = {'points': [{'customdata': ['Brooklyn, New York, USA']}]}
    _, first = fire('map-graph.clickData', click, sel(highlight_place='x'))
    assert first['filter_place'] == 'Brooklyn, New York, USA' and first['highlight_place'] is None
    _, second = fire('map-graph.clickData', click, first)
    assert second['filter_place'] is None


def test_clicks_without_a_marker_do_nothing(fire):
    assert fire('map-graph.clickData', {'points': [{}]})[0] == 204
    assert fire('timeline-graph.clickData', {'points': [{}]})[0] == 204


def test_clear_filter_and_reset(fire, pid):
    jakub = pid('Jakub Kowal')
    start = sel(people=[jakub], focus=jakub, filter_place='P', highlight_place='Q', years=[1900, 1950])
    _, cleared = fire('clear-filter-btn.n_clicks', 1, start)
    assert cleared['filter_place'] is None and cleared['people'] == [jakub] and cleared['years'] == [1900, 1950]
    _, reset = fire('reset-btn.n_clicks', 1, start)
    assert reset == EMPTY


def test_family_toggle_flips_and_drops_stale_filter(fire):
    _, on = fire('family-mode-btn.n_clicks', 1, sel(filter_place='P', highlight_place='Q'))
    assert on['family_mode'] is True and on['filter_place'] is None and on['highlight_place'] is None
    _, off = fire('family-mode-btn.n_clicks', 1, on)
    assert off['family_mode'] is False


def test_family_button_label_follows_mode(dash_call):
    _, out = dash_call('family-mode-btn.children', [sel()], 'selection.data')
    assert out['family-mode-btn']['children'] == 'Show all family migration'
    _, out = dash_call('family-mode-btn.children', [sel(family_mode=True)], 'selection.data')
    assert out['family-mode-btn']['children'] == 'Back to selected person'


# ── growing the selection ────────────────────────────────────────────────

@pytest.mark.parametrize('button,expected', [
    ('add-parents-btn', {'Jakub Kowal', 'Rivka Berg'}),
    ('add-siblings-btn', {'Samuel Kowal', 'Esther Kowal'}),
    ('add-children-btn', {'Daniel Kowal', 'Ruth Kowal'}),
])
def test_add_relative_buttons_extend_the_selection(fire, pid, sample_app, button, expected):
    m = pid('Morris Kowal')
    st, new = fire(f'{button}.n_clicks', 1, sel(people=[m], focus=m))
    assert st == 200 and new['people'][0] == m
    assert {sample_app.names[p] for p in new['people']} - {'Morris Kowal'} == expected


def test_add_descendants_button(fire, pid):
    j = pid('Jakub Kowal')
    _, new = fire('add-descendants-btn.n_clicks', 1, sel(people=[j], focus=j))
    assert len(new['people']) > 10


def test_buttons_do_nothing_without_a_focused_person(fire):
    assert fire('add-parents-btn.n_clicks', 1, sel())[0] == 204
    assert fire('only-person-btn.n_clicks', 1, sel())[0] == 204


def test_remove_focus_and_only_via_the_selection_list(fire, pid):
    m, e = pid('Morris Kowal'), pid('Esther Kowal')
    start = sel(people=[m, e], focus=m)
    _, only = fire('only-person-btn.n_clicks', 1, start)
    assert only['people'] == [m]
    _, gone = fire(({'type': 'remove-person', 'index': m}, 1), state=start)
    assert gone['people'] == [e] and gone['focus'] == e
    _, focused = fire(({'type': 'focus-person', 'index': e}, 1), state=start)
    assert focused['focus'] == e
    assert fire(({'type': 'remove-person', 'index': m}, 0), state=start)[0] == 204   # just rendered


# ── branches and the year range ──────────────────────────────────────────

def test_branch_buttons_create_and_remove_branches(fire, pid):
    j = pid('Jakub Kowal')
    _, one = fire('branch-desc-btn.n_clicks', 1, sel(people=[j], focus=j))
    (b,) = one['branches']
    assert b['label'] == "Jakub Kowal's descendants" and j in b['people']
    _, two = fire('branch-anc-btn.n_clicks', 1, one)
    assert [x['id'] for x in two['branches']] == ['b1', 'b2']
    _, left = fire(({'type': 'remove-branch', 'index': 'b1'}, 1), state=two)
    assert [x['id'] for x in left['branches']] == ['b2']
    _, none = fire('clear-branches-btn.n_clicks', 1, two)
    assert none['branches'] == []


def test_year_slider_sets_the_range_and_full_range_means_all_years(fire, sample_app):
    lo, hi = sample_app.year_bounds
    _, new = fire('year-slider.value', [lo + 20, hi - 10])
    assert new['years'] == [lo + 20, hi - 10]
    _, back = fire('year-slider.value', [lo, hi], new)
    assert back['years'] is None


def test_year_label_and_reset(dash_call, sample_app):
    lo, hi = sample_app.year_bounds
    _, out = dash_call('year-label.children', [[1900, 1950]], 'year-slider.value')
    assert out['year-label']['children'] == '1900 – 1950'
    _, out = dash_call('year-label.children', [[lo, hi]], 'year-slider.value')
    assert '(all)' in out['year-label']['children']
    _, out = dash_call('year-slider.value', [1], 'reset-btn.n_clicks')
    assert out['year-slider']['value'] == [lo, hi]


def test_year_controls_only_on_timeline_and_map(dash_call):
    for tab, shown in (('tree', 'none'), ('timeline', 'flex'), ('map', 'flex')):
        _, out = dash_call('pane-tree.style', [tab], 'view-tabs.active_tab')
        assert out['year-controls']['style']['display'] == shown


def test_action_translation_is_pure_and_ignores_fresh_components():
    from family_tree.callbacks import action_from_trigger as t
    bounds = (1800, 2000)
    assert t('add-parents-btn', 1, bounds) == {'type': 'add', 'relation': 'parents'}
    assert t({'type': 'remove-branch', 'index': 'b2'}, 1, bounds) == {'type': 'branch_remove', 'id': 'b2'}
    assert t({'type': 'remove-branch', 'index': 'b2'}, 0, bounds) is None
    assert t({'type': 'unknown', 'index': 'x'}, 1, bounds) is None
    assert t('year-slider', [1800, 2000], bounds) == {'type': 'years', 'years': None}
    assert t('year-slider', [1700, 2100], bounds) == {'type': 'years', 'years': None}      # clamped
    assert t('year-slider', [1850, 1900], bounds) == {'type': 'years', 'years': [1850, 1900]}
    assert t('year-slider', None, bounds) is None
    assert t('nonsense', 1, bounds) is None


# ── rendering from the selection ─────────────────────────────────────────

def test_panel_prompts_when_nothing_selected(dash_call):
    _, out = dash_call('info-panel.children', [EMPTY], 'selection.data')
    assert out['panel-actions']['style']['display'] == 'none'
    assert 'Click a person' in str(out['info-panel']['children'])


def test_panel_shows_person_and_place_filter_roster(dash_call, pid):
    jakub = pid('Jakub Kowal')
    _, out = dash_call('info-panel.children',
                       [sel(people=[jakub], focus=jakub, filter_place='Brooklyn, New York, USA')],
                       'selection.data')
    text = str(out['info-panel']['children'])
    assert 'Jakub Kowal' in text and 'Recorded here' in text and 'Rivka Berg' in text
    assert out['panel-actions']['style']['display'] == 'block'
    assert out['filter-bar']['style']['display'] == 'block'
    assert 'Brooklyn' in out['filter-text']['children']


def test_timeline_renders_selected_person_and_family(dash_call, pid):
    jakub = pid('Jakub Kowal')
    _, one = dash_call('timeline-graph.figure', [sel(people=[jakub], focus=jakub)], 'selection.data')
    rows = {y for t in one['timeline-graph']['figure']['data'] for y in (t.get('y') or [])}
    assert rows == {'Jakub Kowal'}
    _, fam = dash_call('timeline-graph.figure', [sel(family_mode=True)], 'selection.data')
    fam_rows = {y for t in fam['timeline-graph']['figure']['data'] for y in (t.get('y') or []) if y}
    assert len(fam_rows) > 10                                   # most of the sample family moved


def test_map_renders_journey_and_family_routes(dash_call, pid):
    jakub = pid('Jakub Kowal')
    _, one = dash_call('map-graph.figure', [sel(people=[jakub], focus=jakub)], 'selection.data')
    modes = [t['mode'] for t in one['map-graph']['figure']['data']]
    assert 'lines' in modes and 'markers+text' in modes         # born -> arrow -> died
    _, fam = dash_call('map-graph.figure', [sel(family_mode=True)], 'selection.data')
    note = fam['map-graph']['figure']['layout']['annotations'][0]['text']
    assert 'routes' in note and 'people' in note


def test_selection_with_unknown_person_does_not_crash(dash_call):
    ghost = sel(people=['@I9999@'], focus='@I9999@')
    for out_id in ('timeline-graph.figure', 'map-graph.figure', 'info-panel.children'):
        st, _ = dash_call(out_id, [ghost], 'selection.data')
        assert st == 200, out_id


# ── Phase 4 rendering: years, branches, colours ──────────────────────────

def _two_branches(pid, sample_app):
    from family_tree.relations import Relations
    rel = Relations(sample_app.individuals, sample_app.families)
    k, d = pid('Jakub Kowal'), pid('Thomas Doyle')
    return sel(focus=d, people=[d], branches=[
        {'id': 'b1', 'label': "Jakub Kowal's descendants", 'people': [k] + rel.descendants(k)},
        {'id': 'b2', 'label': "Thomas Doyle's descendants", 'people': [d] + rel.descendants(d)}])


def test_timeline_compares_branches_with_a_legend(dash_call, pid, sample_app):
    _, out = dash_call('timeline-graph.figure', [_two_branches(pid, sample_app)], 'selection.data')
    fig = out['timeline-graph']['figure']
    legend = {t['name'] for t in fig['data'] if t.get('showlegend')}
    assert legend == {"Jakub Kowal's descendants", "Thomas Doyle's descendants"}
    assert fig['layout']['showlegend'] is True


def test_map_compares_branches_in_their_own_colours(dash_call, pid, sample_app):
    _, out = dash_call('map-graph.figure', [_two_branches(pid, sample_app)], 'selection.data')
    fig = out['map-graph']['figure']
    assert fig['layout']['showlegend'] is True
    assert 'branches' in fig['layout']['annotations'][0]['text']
    assert len({t['line']['color'] for t in fig['data'] if t.get('mode') == 'lines'}) == 2


def test_year_range_limits_the_timeline_and_the_map(dash_call, pid):
    j = pid('Jakub Kowal')
    s = sel(people=[j], focus=j, years=[1925, 1945])
    _, out = dash_call('timeline-graph.figure', [s], 'selection.data')
    fig = out['timeline-graph']['figure']
    xs = [x for t in fig['data'] if t.get('mode') == 'markers' for x in (t.get('x') or [])]
    assert xs and all(1925 <= x <= 1946 for x in xs)
    assert fig['layout']['xaxis']['range'] == [1925, 1946]
    _, out = dash_call('map-graph.figure', [s], 'selection.data')
    labels = [lab for t in out['map-graph']['figure']['data'] if t.get('mode') == 'markers+text' for lab in t['text']]
    assert labels and all(any(ch.isdigit() for ch in lab) for lab in labels)      # "Residence 1930", not "Born"


def test_year_range_applies_to_family_mode_too(dash_call):
    _, out = dash_call('map-graph.figure', [sel(family_mode=True, years=[1900, 1930])], 'selection.data')
    note = out['map-graph']['figure']['layout']['annotations'][0]['text']
    assert 'during the selected years' in note
    _, out = dash_call('timeline-graph.figure', [sel(family_mode=True, years=[1900, 1930])], 'selection.data')
    assert out['timeline-graph']['figure']['layout']['xaxis']['range'] == [1900, 1931]


def test_a_range_with_no_moves_says_so(dash_call):
    _, out = dash_call('map-graph.figure', [sel(family_mode=True, years=[1700, 1701])], 'selection.data')
    assert '1700' in out['map-graph']['figure']['layout']['annotations'][0]['text']


def test_people_colours_follow_the_selection(dash_call, pid, sample_app):
    from family_tree.config import PERSON_COLORS
    a, b = pid('Jakub Kowal'), pid('Rivka Berg')
    _, out = dash_call('people-colors.data', [sel(people=[a, b], focus=a)], 'selection.data')
    assert out['people-colors']['data'] == {a: PERSON_COLORS[0], b: PERSON_COLORS[1]}
    s = _two_branches(pid, sample_app)
    _, out = dash_call('people-colors.data', [s], 'selection.data')
    colours = out['people-colors']['data']
    assert colours[s['branches'][0]['people'][0]] == PERSON_COLORS[0]
    assert colours[s['branches'][1]['people'][0]] == PERSON_COLORS[1]


def test_selection_and_branch_lists_render(dash_call, pid, sample_app):
    a, b = pid('Jakub Kowal'), pid('Rivka Berg')
    _, out = dash_call('selection-list.children', [sel(people=[a, b], focus=a)], 'selection.data')
    text = str(out['selection-list']['children'])
    assert 'Selected (2)' in text and 'Jakub Kowal' in text and 'Rivka Berg' in text
    _, one = dash_call('selection-list.children', [sel(people=[a], focus=a)], 'selection.data')
    assert 'Selected' not in str(one['selection-list']['children'])            # a single person needs no list
    _, out = dash_call('branch-list.children', [_two_branches(pid, sample_app)], 'selection.data')
    assert out['branch-bar']['style']['display'] == 'block'
    assert "Jakub Kowal's descendants" in str(out['branch-list']['children'])
    _, none = dash_call('branch-list.children', [sel()], 'selection.data')
    assert none['branch-bar']['style']['display'] == 'none'


def test_selection_note_is_shown(dash_call):
    _, out = dash_call('selection-list.children', [sel(note='Showing the first 60 of 99 people.')], 'selection.data')
    assert 'first 60 of 99' in str(out['selection-list']['children'])
