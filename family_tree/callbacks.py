"""Dash callback definitions for search, node interaction, and highlighting."""
from __future__ import annotations
import json
import dash
from dash import html, Input, Output, State, callback_context, ALL
from .stylesheet import STYLESHEET, DIM_NODE, DIM_EDGE
from .selection import branch_color, branch_label, colors_for, normalise, note_text, reduce
from .views import (build_timeline, build_map, build_family_timeline, build_family_map,
                    filter_events_by_years, place_people)
from .components import default_info_panel, info_card, pane_style, person_name, swatch
from .events import localize_events
from .graph_builder import lifespan_text
from .i18n import LANGS, norm_lang, t
from .layout import STATIC_LABELS, build_issues_panel, counts_text
from .names import fold
from .places import load_places


def _build_dynamic_stylesheet(matching_ids: set[str]) -> list[dict]:
    """Dim all nodes/edges, then highlight the given set of node IDs."""
    return STYLESHEET + [
        DIM_NODE,
        DIM_EDGE,
        *[
            {
                'selector': f'node[id = "{nid}"]',
                'style': {
                    'opacity':      1,
                    'border-color': '#22AA44',
                    'border-width': 3,
                }
            }
            for nid in matching_ids
        ],
    ]


def _search_panel(query, elements, lang: str):
    """Results list for *query* in *lang*, and the ids that matched (``None, None``: no search).

    A name matches in either script, so Latin and Cyrillic both find the same person.
    """
    if not query or len(query.strip()) < 2:
        return None, None
    q = fold(query.strip())
    matched = [
        el['data']
        for el in (elements or [])
        if 'source' not in el.get('data', {})
        and not el['data'].get('id', '').startswith('fam_')
        and (q in fold(el['data'].get('full_name', ''))
             or q in fold(el['data'].get('full_name_ru', '')))
    ]
    if not matched:
        return html.P(
            t('search.none', lang, query=query),
            className='text-muted',
            style={'fontSize': '0.82rem', 'marginTop': '4px'},
        ), set()

    items = [html.P(
        t('search.matches', lang, n=len(matched)),
        style={'fontSize': '0.75rem', 'color': '#22AA44', 'margin': '4px 0'},
    )]
    for d in matched[:50]:
        items.append(html.Div([
            html.Span(person_name(d, lang),
                      style={'fontSize': '0.8rem', 'fontWeight': '500', 'display': 'block'}),
            html.Span(lifespan_text(d.get('birth_year'), d.get('death_year'), lang)
                      if ('birth_year' in d or 'death_year' in d) else d.get('lifespan', ''),
                      style={'fontSize': '0.72rem', 'color': '#aaaaaa'}),
        ],
            id={'type': 'search-result', 'index': d['id']},
            n_clicks=0,
            style={
                'padding':      '5px 6px',
                'cursor':       'pointer',
                'borderRadius': '4px',
                'marginBottom': '2px',
                'borderBottom': '1px solid #1e2a4a',
            },
        ))
    return (html.Div(items, style={'maxHeight': '260px', 'overflowY': 'auto'}),
            {d['id'] for d in matched})


def register_callbacks(app: dash.Dash, data, places_file: str | None = None) -> None:
    """Register every callback on *app*.

    *data* is the loaded :class:`~family_tree.data.FamilyData`; *places_file* is the JSON
    place lookup used by the map (``None`` means ``$PLACES_FILE`` / ``data/places.json``).
    """
    register_view_callbacks(app, data, places_file)

    # ── Search / click / reset ────────────────────────────────────────────
    @app.callback(
        Output('search-results-panel', 'children'),
        Output('family-graph', 'stylesheet'),
        Input('family-graph', 'tapNodeData'),
        Input('search-input', 'value'),
        Input('reset-btn', 'n_clicks'),
        State('family-graph', 'elements'),
        State('lang', 'data'),
        prevent_initial_call=True,
    )
    def handle_interaction(node_data, search_query, reset_clicks, elements, lang=None):
        ctx     = callback_context
        trigger = ctx.triggered[0]['prop_id'] if ctx.triggered else ''

        if 'reset-btn' in trigger:
            return None, STYLESHEET

        if 'search-input' in trigger:
            panel, matching_ids = _search_panel(search_query, elements, norm_lang(lang))
            if panel is None:
                return None, STYLESHEET
            if not matching_ids:
                return panel, STYLESHEET
            return panel, _build_dynamic_stylesheet(matching_ids)

        # Node click: the person panel is rendered from the shared selection.
        return dash.no_update, STYLESHEET

    # ── Language switch: re-word an open search list (the highlight stays) ──
    @app.callback(
        Output('search-results-panel', 'children', allow_duplicate=True),
        Input('lang', 'data'),
        State('search-input', 'value'),
        State('family-graph', 'elements'),
        prevent_initial_call=True,
    )
    def relabel_search(lang, search_query, elements):
        panel, _ids = _search_panel(search_query, elements, norm_lang(lang))
        if panel is None:
            raise dash.exceptions.PreventUpdate
        return panel

    # ── Search result click → highlight + pan ────────────────────────────
    @app.callback(
        Output('family-graph', 'stylesheet', allow_duplicate=True),
        Output('pan-to-store', 'data'),
        Input({'type': 'search-result', 'index': ALL}, 'n_clicks'),
        State({'type': 'search-result', 'index': ALL}, 'id'),
        State('family-graph', 'elements'),
        prevent_initial_call=True,
    )
    def on_search_result_click(n_clicks_list, id_list, elements):
        ctx = callback_context
        if not ctx.triggered or not any(n for n in n_clicks_list if n):
            raise dash.exceptions.PreventUpdate
        triggered = ctx.triggered[0]['prop_id']
        try:
            comp_id = json.loads(triggered.rsplit('.', 1)[0])
            node_id = comp_id['index']
        except Exception:
            raise dash.exceptions.PreventUpdate from None

        node_data = None
        position  = None
        for el in (elements or []):
            if el.get('data', {}).get('id') == node_id:
                node_data = el['data']
                position  = el.get('position')
                break

        if not node_data:
            raise dash.exceptions.PreventUpdate

        return _build_dynamic_stylesheet({node_id}), position

    # Hover highlighting is client-side (see app.py): Cytoscape has no
    # mouse-out prop for Dash, and a server round-trip per hover is slow.

    # ── Issue item click → red highlight ─────────────────────────────────
    @app.callback(
        Output('family-graph', 'stylesheet', allow_duplicate=True),
        Input({'type': 'issue-item', 'index': ALL}, 'n_clicks'),
        State({'type': 'issue-item', 'index': ALL}, 'id'),
        prevent_initial_call=True,
    )
    def highlight_issue_node(n_clicks_list, id_list):
        ctx = callback_context
        if not ctx.triggered or not any(n_clicks_list):
            raise dash.exceptions.PreventUpdate
        triggered_id = ctx.triggered[0]['prop_id']
        try:
            comp_id = json.loads(triggered_id.rsplit('.', 1)[0])
            node_id = comp_id['index'].rsplit('#', 1)[0]
        except Exception:
            raise dash.exceptions.PreventUpdate from None
        return STYLESHEET + [
            DIM_NODE,
            DIM_EDGE,
            {
                'selector': f'node[id = "{node_id}"]',
                'style': {
                    'opacity':          1,
                    'border-color':     '#ff6b6b',
                    'border-width':     4,
                    'background-color': '#ff3333',
                },
            },
        ]


_BUTTON_ACTIONS = {
    'clear-filter-btn':   {'type': 'clear_filter'},
    'reset-btn':          {'type': 'reset'},
    'family-mode-btn':    {'type': 'family_toggle'},
    'add-parents-btn':    {'type': 'add', 'relation': 'parents'},
    'add-siblings-btn':   {'type': 'add', 'relation': 'siblings'},
    'add-children-btn':   {'type': 'add', 'relation': 'children'},
    'add-descendants-btn': {'type': 'add', 'relation': 'descendants'},
    'only-person-btn':    {'type': 'only'},
    'branch-desc-btn':    {'type': 'branch_new', 'relation': 'descendants'},
    'branch-anc-btn':     {'type': 'branch_new', 'relation': 'ancestors'},
    'clear-branches-btn': {'type': 'branches_clear'},
}
# pattern-matching components -> (action type, key that carries the id)
_PATTERN_ACTIONS = {
    'search-result': ('select', 'pid'),
    'focus-person':  ('focus', 'pid'),
    'remove-person': ('remove', 'pid'),
    'remove-branch': ('branch_remove', 'id'),
}


def action_from_trigger(trig, value, year_bounds: tuple[int, int]) -> dict | None:
    """Translate the Dash input that fired into a selection action (``None`` = ignore).

    Pure, so the mapping from UI events to selection logic can be tested directly.
    """
    if isinstance(trig, dict):                                  # pattern-matching component
        spec = _PATTERN_ACTIONS.get(trig.get('type'))
        if not spec or not value:                               # n_clicks 0/None: just rendered
            return None
        return {'type': spec[0], spec[1]: trig['index']}

    if trig in _BUTTON_ACTIONS:
        return dict(_BUTTON_ACTIONS[trig])

    if trig == 'family-graph':                                  # tapped a node in the tree
        if not value or value.get('id', '').startswith('fam_'):
            return None
        return {'type': 'select', 'pid': value['id']}

    if trig in ('timeline-graph', 'map-graph'):
        point = ((value or {}).get('points') or [{}])[0]
        data = point.get('customdata')
        if not data:
            return None
        if trig == 'timeline-graph':
            return {'type': 'timeline_click', 'pid': data[0], 'place': data[1]}
        return {'type': 'map_click', 'place': data[0]}

    if trig == 'year-slider':
        if not value or len(value) != 2:
            return None
        lo, hi = max(int(value[0]), year_bounds[0]), min(int(value[1]), year_bounds[1])
        return {'type': 'years', 'years': None if (lo, hi) == tuple(year_bounds) else [lo, hi]}

    return None


def _selection_inputs():
    return [
        Input('family-graph', 'tapNodeData'),
        Input({'type': 'search-result', 'index': ALL}, 'n_clicks'),
        Input('timeline-graph', 'clickData'),
        Input('map-graph', 'clickData'),
        Input('clear-filter-btn', 'n_clicks'),
        Input('reset-btn', 'n_clicks'),
        Input('family-mode-btn', 'n_clicks'),
        Input('add-parents-btn', 'n_clicks'),
        Input('add-siblings-btn', 'n_clicks'),
        Input('add-children-btn', 'n_clicks'),
        Input('add-descendants-btn', 'n_clicks'),
        Input('only-person-btn', 'n_clicks'),
        Input({'type': 'focus-person', 'index': ALL}, 'n_clicks'),
        Input({'type': 'remove-person', 'index': ALL}, 'n_clicks'),
        Input('branch-desc-btn', 'n_clicks'),
        Input('branch-anc-btn', 'n_clicks'),
        Input({'type': 'remove-branch', 'index': ALL}, 'n_clicks'),
        Input('clear-branches-btn', 'n_clicks'),
        Input('year-slider', 'value'),
    ]


def _small_note(text: str, color: str = '#aaaaaa') -> html.P:
    return html.P(text, className='mb-1', style={'fontSize': '0.72rem', 'color': color})


def register_view_callbacks(app: dash.Dash, data, places_file: str | None = None) -> None:
    """Shared selection + Tree / Timeline / Map view switching."""
    person_data, names, events = data.person_data, data.names, data.person_events
    relations, year_bounds = data.relations, data.year_bounds
    names_for = data.names_for              # (lang) -> {id: display name}; `data` is shadowed below
    family = data

    # ── Tab buttons in the person panel switch the view ──────────────────
    @app.callback(
        Output('view-tabs', 'active_tab'),
        Input('open-timeline-btn', 'n_clicks'),
        Input('open-map-btn', 'n_clicks'),
        prevent_initial_call=True,
    )
    def switch_view(_t, _m):
        return 'timeline' if callback_context.triggered_id == 'open-timeline-btn' else 'map'

    # ── Show exactly one of the three stacked panes ──────────────────────
    @app.callback(
        Output('pane-tree', 'style'),
        Output('pane-timeline', 'style'),
        Output('pane-map', 'style'),
        Output('family-mode-btn', 'style'),
        Output('year-controls', 'style'),
        Input('view-tabs', 'active_tab'),
    )
    def show_pane(active):
        on = active in ('timeline', 'map')
        btn = {'display': 'block' if on else 'none', 'marginRight': '12px'}
        years = {'display': 'flex' if on else 'none', 'alignItems': 'center', 'marginRight': '16px'}
        return (*(pane_style(t, active == t) for t in ('tree', 'timeline', 'map')), btn, years)

    # ── The single writer of the shared selection ────────────────────────
    @app.callback(
        Output('selection', 'data'),
        *_selection_inputs(),
        State('selection', 'data'),
        prevent_initial_call=True,
    )
    def update_selection(*args):
        sel = args[-1]
        trig = callback_context.triggered_id
        value = callback_context.triggered[0]['value'] if callback_context.triggered else None
        action = action_from_trigger(trig, value, year_bounds)
        new = reduce(sel, action, relations, names) if action else None
        if new is None:
            raise dash.exceptions.PreventUpdate
        return new

    # ── Year slider: label, and back to the full range on Reset ──────────
    @app.callback(Output('year-label', 'children'), Input('year-slider', 'value'), Input('lang', 'data'))
    def year_label(value, lang=None):
        lo, hi = value or year_bounds
        return f'{lo} – {hi}' + ('  ' + t('years.all', lang) if (lo, hi) == tuple(year_bounds) else '')

    @app.callback(Output('year-slider', 'value'), Input('reset-btn', 'n_clicks'),
                  prevent_initial_call=True)
    def reset_years(_):
        return list(year_bounds)

    # ── Persistent person panel ──────────────────────────────────────────
    @app.callback(
        Output('info-panel', 'children'),
        Output('panel-actions', 'style'),
        Output('filter-bar', 'style'),
        Output('filter-text', 'children'),
        Input('selection', 'data'),
        Input('lang', 'data'),
    )
    def render_panel(sel, lang=None):
        lang = norm_lang(lang)
        sel = normalise(sel)
        focus = sel['focus']
        data = person_data.get(focus)
        place = sel['filter_place']
        hidden, shown = {'display': 'none'}, {'display': 'block', 'marginBottom': '8px'}

        # The person card and the place roster are independent: a place can be
        # filtered (e.g. in whole-family mode) before anyone has been selected.
        children = []
        if data:
            color = colors_for(sel).get(focus, '#4CC9F0')
            children.append(html.Div([
                html.Div([swatch(color), html.Span(t('panel.events', lang, n=len(events.get(focus, []))),
                          style={'fontSize': '0.75rem', 'color': '#aaaaaa'})],
                         style={'marginBottom': '6px'}),
                info_card(data, lang),
            ]))

        filter_text = ''
        if place:
            filter_text = t('panel.place_filter', lang, place=place)
            rows = [
                html.Div([html.Span(n, style={'fontWeight': '600', 'fontSize': '0.78rem'}),
                          html.Span(f' · {what}', style={'color': '#aaaaaa', 'fontSize': '0.73rem'})],
                         style={'padding': '3px 0', 'borderBottom': '1px solid #1e2a4a'})
                for _pid, n, what in place_people(place, localize_events(events, lang),
                                                  names_for(lang), lang)[:40]
            ]
            children.append(html.Div([
                html.P(t('panel.recorded_here', lang), className='mb-1 mt-2',
                       style={'fontSize': '0.75rem', 'color': '#22AA44'}),
                html.Div(rows, style={'maxHeight': '200px', 'overflowY': 'auto'}),
            ]))

        if not children:
            return default_info_panel(lang), hidden, hidden, ''
        return (html.Div(children), shown if data else hidden,
                shown if place else hidden, filter_text)

    # ── Who is selected (individual mode) ────────────────────────────────
    @app.callback(Output('selection-list', 'children'), Input('selection', 'data'), Input('lang', 'data'))
    def render_selection_list(sel, lang=None):
        lang = norm_lang(lang)
        sel = normalise(sel)
        shown_names = names_for(lang)
        text = note_text(sel, lang)
        note = [_small_note(text, '#FFD166')] if text else []
        if sel['branches'] or sel['family_mode'] or len(sel['people']) < 2:
            return note
        colors = colors_for(sel)
        rows = []
        for pid in sel['people']:
            on = pid == sel['focus']
            rows.append(html.Div([
                swatch(colors.get(pid, '#4CC9F0')),
                html.Span(shown_names.get(pid, pid), id={'type': 'focus-person', 'index': pid}, n_clicks=0,
                          style={'cursor': 'pointer', 'fontSize': '0.78rem',
                                 'fontWeight': '700' if on else '400', 'flex': '1'}),
                html.Span('×', id={'type': 'remove-person', 'index': pid}, n_clicks=0,
                          title=t('selection.remove', lang),
                          style={'cursor': 'pointer', 'color': '#ff6b6b', 'padding': '0 6px'}),
            ], style={'display': 'flex', 'alignItems': 'center', 'padding': '2px 0',
                      'borderBottom': '1px solid #1e2a4a'}))
        return [_small_note(t('selection.selected', lang, n=len(sel['people']))), *note,
                html.Div(rows, style={'maxHeight': '220px', 'overflowY': 'auto'})]

    # ── Branches being compared ──────────────────────────────────────────
    @app.callback(Output('branch-list', 'children'), Output('branch-bar', 'style'),
                  Input('selection', 'data'), Input('lang', 'data'))
    def render_branch_list(sel, lang=None):
        lang = norm_lang(lang)
        sel = normalise(sel)
        if not sel['branches']:
            return [], {'display': 'none'}
        rows = []
        for b in sel['branches']:
            rows.append(html.Div([
                swatch(colors_for(sel).get(b['people'][0], '#4CC9F0')),
                html.Span(f"{branch_label(b, names_for(lang), lang)} ({len(b['people'])})",
                          style={'fontSize': '0.78rem', 'flex': '1'}),
                html.Span('×', id={'type': 'remove-branch', 'index': b['id']}, n_clicks=0,
                          title=t('branches.remove', lang),
                          style={'cursor': 'pointer', 'color': '#ff6b6b', 'padding': '0 6px'}),
            ], style={'display': 'flex', 'alignItems': 'center', 'padding': '2px 0',
                      'borderBottom': '1px solid #1e2a4a'}))
        return rows, {'display': 'block', 'marginTop': '8px'}

    # ── Colours: one source of truth, applied to the Tree by app.py's JS ──
    @app.callback(Output('people-colors', 'data'), Input('selection', 'data'))
    def people_colors(sel):
        return colors_for(sel)

    # ── Timeline and Map render from the selection ───────────────────────
    def _groups(sel, lang):
        shown_names = names_for(lang)
        return [(branch_label(b, shown_names, lang), branch_color(i), b['people'])
                for i, b in enumerate(sel['branches'])]

    @app.callback(
        Output('timeline-graph', 'figure'),
        Input('selection', 'data'),
        Input('lang', 'data'),
    )
    def render_timeline(sel, lang=None):
        lang = norm_lang(lang)
        sel = normalise(sel)
        years = sel['years']
        shown = localize_events(filter_events_by_years(events, years), lang)
        shown_names = names_for(lang)
        if sel['family_mode']:
            return build_family_timeline(shown_names, shown, load_places(places_file), sel['filter_place'],
                                         sel['highlight_place'], years=years, lang=lang)
        if sel['branches']:
            people = list(dict.fromkeys(p for b in sel['branches'] for p in b['people']))
            return build_timeline(people, shown_names, shown, sel['filter_place'], sel['highlight_place'],
                                  colors=colors_for(sel), groups=_groups(sel, lang), years=years,
                                  lang=lang)
        return build_timeline(sel['people'], shown_names, shown, sel['filter_place'],
                              sel['highlight_place'], colors=colors_for(sel), years=years, lang=lang)

    @app.callback(
        Output('map-graph', 'figure'),
        Input('selection', 'data'),
        Input('lang', 'data'),
    )
    def render_map(sel, lang=None):
        lang = norm_lang(lang)
        sel = normalise(sel)
        years = sel['years']
        shown = localize_events(filter_events_by_years(events, years), lang)
        shown_names = names_for(lang)
        ranged = bool(years)
        everyone = {p for p, d in person_data.items() if d.get('is_deceased')}
        if sel['family_mode']:
            return build_family_map(shown_names, shown, load_places(places_file), everyone,
                                    sel['filter_place'], sel['highlight_place'], ranged=ranged,
                                    years=years, lang=lang)
        if sel['branches']:
            return build_family_map(shown_names, shown, load_places(places_file), everyone,
                                    sel['filter_place'], sel['highlight_place'], ranged=ranged,
                                    groups=_groups(sel, lang), years=years, lang=lang)
        return build_map(sel['people'], shown_names, shown, load_places(places_file),
                         sel['filter_place'], sel['highlight_place'],
                         {p for p in sel['people'] if p in everyone},
                         colors=colors_for(sel), ranged=ranged, lang=lang)

    @app.callback(
        Output('family-mode-btn', 'children'),
        Output('family-mode-btn', 'outline'),
        Input('selection', 'data'),
        Input('lang', 'data'),
    )
    def family_button(sel, lang=None):
        on = bool(normalise(sel)['family_mode'])
        return t('btn.family_mode_back' if on else 'btn.family_mode', lang), not on

    # ── The language button ──────────────────────────────────────────────
    @app.callback(
        Output('lang', 'data'),
        Input('lang-en-btn', 'n_clicks'),
        Input('lang-ru-btn', 'n_clicks'),
        prevent_initial_call=True,
    )
    def choose_language(_en, _ru):
        code = (callback_context.triggered_id or '').removeprefix('lang-').removesuffix('-btn')
        if code not in LANGS:
            raise dash.exceptions.PreventUpdate
        return code

    # Every fixed label, the counts, the issues list and the button highlight in one go.
    @app.callback(
        *[Output(cid, prop) for cid, prop, _key in STATIC_LABELS],
        Output('sidebar-counts', 'children'),
        Output('issues-panel', 'children'),
        *[Output(f'lang-{code}-btn', prop) for code in LANGS for prop in ('outline', 'active')],
        Input('lang', 'data'),
    )
    def apply_language(lang=None):
        lang = norm_lang(lang)
        buttons = [flag for code in LANGS for flag in (code != lang, code == lang)]
        return [*[t(key, lang) for _cid, _prop, key in STATIC_LABELS],
                counts_text(family, lang), build_issues_panel(family, lang), *buttons]
