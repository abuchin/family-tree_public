"""The page layout: sidebar (search, person panel, issues) and the Tree / Timeline / Map views."""
from __future__ import annotations

import dash_bootstrap_components as dbc
import dash_cytoscape as cyto
from dash import dcc, html

from .components import default_info_panel, pane_style
from .config import COLORS, PRESET_LAYOUT
from .i18n import LANGS, default_lang, t
from .selection import fresh
from .stylesheet import STYLESHEET
from .validator import issue_texts

cyto.load_extra_layouts()

# ── Layout helpers ─────────────────────────────────────────────────────────
SIDEBAR_STYLE = {
    'height':          '100vh',
    'overflowY':       'auto',
    'padding':         '16px',
    'backgroundColor': '#16213e',
    'borderRight':     '1px solid #0f3460',
}

TABS_HEIGHT = 46   # px — height of the Tree / Timeline / Map tab bar

GRAPH_STYLE = {
    'width':           '100%',
    'height':          f'calc(100vh - {TABS_HEIGHT}px)',
    'backgroundColor': COLORS['background'],
}



def build_issues_panel(data, lang: str = 'en'):
    """The collapsible list of data-quality problems, worded for *lang*."""
    issues = data.issues
    if not issues:
        return html.Div()
    names = data.names_for(lang)

    errors = [i for i in issues if i.severity == 'error']

    badge_color = 'danger' if errors else 'warning'
    header = html.Span([
        t('issues.title', lang) + ' ',
        dbc.Badge(str(len(issues)), color=badge_color, pill=True),
    ], style={'fontSize': '0.82rem', 'fontWeight': '600'})

    rows = []
    for n, iss in enumerate(issues):
        icon  = '✖' if iss.severity == 'error' else '⚠'
        color = '#ff6b6b' if iss.severity == 'error' else '#ffd93d'
        kind, description, name = issue_texts(iss, lang, names)
        rows.append(
            html.Div([
                html.Span(icon,     style={'color': color, 'marginRight': '5px', 'fontSize': '0.75rem'}),
                html.Span(name, style={'fontWeight': '600', 'fontSize': '0.78rem', 'display': 'block'}),
                html.Span(f'{kind}: {description}',
                          style={'color': '#aaaaaa', 'fontSize': '0.73rem'}),
            ],
            # index must be unique even when one person has several issues
            id={'type': 'issue-item', 'index': f'{iss.node_id}#{n}'},
            n_clicks=0,
            style={
                'padding':      '6px 4px',
                'borderBottom': '1px solid #1e2a4a',
                'cursor':       'pointer',
            }),
        )

    return dbc.Accordion([
        dbc.AccordionItem(
            html.Div(rows, style={'maxHeight': '300px', 'overflowY': 'auto'}),
            title=header,
        ),
    ], start_collapsed=True, flush=True,
       style={'fontSize': '0.8rem', 'marginTop': '4px'})


def _legend(lang: str = 'en'):
    def item(color: str, key: str, last: bool = False):
        return html.Div([
            html.Span(style={
                'display': 'inline-block', 'width': 14, 'height': 14,
                'borderRadius': 3, 'backgroundColor': color,
                'marginRight': 5, 'verticalAlign': 'middle',
            }),
            html.Span(t(key, lang), id=f'legend-{key.split(".")[-1]}', style={'fontSize': '0.78rem'}),
        ], style={'display': 'inline-block'} if last else {'marginRight': 12, 'display': 'inline-block'})

    return html.Div([
        item(COLORS['male'], 'legend.male'),
        item(COLORS['female'], 'legend.female'),
        item(COLORS['unknown'], 'legend.unknown', last=True),
    ], style={'marginBottom': '8px'})


# Labels that never change except with the language: (component id, property, catalogue key).
# One callback (see callbacks.py) rewrites all of them when the language button is pressed.
STATIC_LABELS = [
    ('sidebar-title',        'children',    'app.title'),
    ('search-input',         'placeholder', 'search.placeholder'),
    ('reset-btn',            'children',    'btn.reset'),
    ('legend-male',          'children',    'legend.male'),
    ('legend-female',        'children',    'legend.female'),
    ('legend-unknown',       'children',    'legend.unknown'),
    ('open-timeline-btn',    'children',    'tab.timeline'),
    ('open-map-btn',         'children',    'tab.map'),
    ('lbl-add',              'children',    'actions.add'),
    ('add-parents-btn',      'children',    'btn.parents'),
    ('add-siblings-btn',     'children',    'btn.siblings'),
    ('add-children-btn',     'children',    'btn.children'),
    ('add-descendants-btn',  'children',    'btn.all_descendants'),
    ('only-person-btn',      'children',    'btn.only_person'),
    ('lbl-compare',          'children',    'actions.compare'),
    ('branch-desc-btn',      'children',    'btn.branch_desc'),
    ('branch-anc-btn',       'children',    'btn.branch_anc'),
    ('lbl-branches',         'children',    'branches.title'),
    ('clear-branches-btn',   'children',    'btn.clear_branches'),
    ('clear-filter-btn',     'children',    'btn.clear_filter'),
    ('tab-tree',             'label',       'tab.tree'),
    ('tab-timeline',         'label',       'tab.timeline'),
    ('tab-map',              'label',       'tab.map'),
    ('lbl-years',            'children',    'years.label'),
    ('timeline-note',        'children',    'timeline.note'),
]


def counts_text(data, lang: str) -> str:
    """``25 people · 7 families`` in *lang*."""
    return (f'{t("count.people", lang, n=data.total_people)} · '
            f'{t("count.families", lang, n=data.total_families)}')


def language_buttons(lang: str):
    """The EN | RU switch.  The active language is filled, the other one outlined."""
    return [dbc.Button(code.upper(), id=f'lang-{code}-btn', size='sm', color='info',
                       outline=code != lang, active=code == lang,
                       style={'fontSize': '0.72rem', 'padding': '1px 8px'})
            for code in LANGS]


def build_layout(data):
    """The whole page for *data*: sidebar (search, person panel, issues) and the three views."""
    lang = default_lang()
    legend = _legend(lang)
    return dbc.Container(
        [dcc.Store(id='lang', storage_type='local', data=lang),
         dcc.Store(id='lang-sink'),
         dcc.Store(id='pan-to-store'),
         dcc.Store(id='hover-init'),
         dcc.Store(id='people-colors', data={}),
         dcc.Store(id='tree-color-sink'),
         dcc.Store(id='selection', data=fresh()),
         dbc.Row([
    
            # ── LEFT SIDEBAR ──────────────────────────────────────────────────
            dbc.Col([
                html.Div([
                    html.H5(t('app.title', lang), id='sidebar-title', className='mb-1',
                            style={'fontWeight': '700', 'letterSpacing': '0.5px'}),
                    dbc.ButtonGroup(language_buttons(lang)),
                ], style={'display': 'flex', 'justifyContent': 'space-between',
                          'alignItems': 'center'}),
                html.P(
                    counts_text(data, lang), id='sidebar-counts',
                    className='text-muted mb-3',
                    style={'fontSize': '0.8rem'},
                ),
    
                dcc.Input(
                    id='search-input',
                    type='text',
                    placeholder=t('search.placeholder', lang),
                    debounce=True,
                    style={
                        'width':           '100%',
                        'padding':         '8px 10px',
                        'borderRadius':    '6px',
                        'border':          '1px solid #0f3460',
                        'backgroundColor': '#0f3460',
                        'color':           '#e0e0e0',
                        'fontSize':        '0.875rem',
                        'marginBottom':    '8px',
                    },
                ),
                dbc.Button(
                    t('btn.reset', lang),
                    id='reset-btn',
                    size='sm',
                    color='secondary',
                    outline=True,
                    className='mb-3',
                    style={'width': '100%', 'fontSize': '0.8rem'},
                ),
    
                html.Hr(style={'borderColor': '#0f3460', 'margin': '8px 0'}),
                legend,
                html.Hr(style={'borderColor': '#0f3460', 'margin': '8px 0'}),
                html.Div(id='search-results-panel'),
                html.Hr(style={'borderColor': '#0f3460', 'margin': '8px 0'}),
                html.Div(id='info-panel', children=default_info_panel(lang)),
                html.Div(id='panel-actions', style={'display': 'none'}, children=[
                    dbc.ButtonGroup([
                        dbc.Button(t('tab.timeline', lang), id='open-timeline-btn', size='sm',
                                   color='info', outline=True),
                        dbc.Button(t('tab.map', lang), id='open-map-btn', size='sm',
                                   color='info', outline=True),
                    ], style={'width': '100%'}),
                    html.P(t('actions.add', lang), id='lbl-add', className='mb-1 mt-2',
                           style={'fontSize': '0.72rem', 'color': '#aaaaaa'}),
                    dbc.ButtonGroup([
                        dbc.Button(t('btn.parents', lang), id='add-parents-btn', size='sm', color='secondary', outline=True),
                        dbc.Button(t('btn.siblings', lang), id='add-siblings-btn', size='sm', color='secondary', outline=True),
                        dbc.Button(t('btn.children', lang), id='add-children-btn', size='sm', color='secondary', outline=True),
                        dbc.Button(t('btn.all_descendants', lang), id='add-descendants-btn', size='sm',
                                   color='secondary', outline=True),
                    ], style={'width': '100%', 'flexWrap': 'wrap'}),
                    dbc.Button(t('btn.only_person', lang), id='only-person-btn', size='sm', color='link',
                               className='p-0 mt-1', style={'fontSize': '0.72rem'}),
                    html.P(t('actions.compare', lang), id='lbl-compare', className='mb-1 mt-2',
                           style={'fontSize': '0.72rem', 'color': '#aaaaaa'}),
                    dbc.ButtonGroup([
                        dbc.Button(t('btn.branch_desc', lang), id='branch-desc-btn', size='sm',
                                   color='success', outline=True),
                        dbc.Button(t('btn.branch_anc', lang), id='branch-anc-btn', size='sm',
                                   color='success', outline=True),
                    ], style={'width': '100%'}),
                ]),
                html.Div(id='selection-list', className='mt-2'),
                html.Div(id='branch-bar', style={'display': 'none'}, children=[
                    html.P(t('branches.title', lang), id='lbl-branches', className='mb-1', style={'fontSize': '0.72rem', 'color': '#aaaaaa'}),
                    html.Div(id='branch-list'),
                    dbc.Button(t('btn.clear_branches', lang), id='clear-branches-btn', size='sm', color='secondary',
                               outline=True, className='mt-1', style={'width': '100%'}),
                ]),
                html.Div(id='filter-bar', style={'display': 'none'}, children=[
                    html.Span(id='filter-text', style={'fontSize': '0.75rem', 'color': '#FF8C00',
                                                       'display': 'block', 'marginBottom': '4px'}),
                    dbc.Button(t('btn.clear_filter', lang), id='clear-filter-btn', size='sm',
                               color='warning', outline=True, style={'width': '100%'}),
                ]),
                html.Hr(style={'borderColor': '#0f3460', 'margin': '8px 0'}),
                html.Div(id='issues-panel', children=build_issues_panel(data, lang)),
    
            ], width=3, style=SIDEBAR_STYLE),
    
            # ── MAIN: view tabs + stacked panes ───────────────────────────────
            dbc.Col([
                html.Div([
                    dbc.Tabs(
                        [dbc.Tab(label=t('tab.tree', lang), tab_id='tree', id='tab-tree'),
                         dbc.Tab(label=t('tab.timeline', lang), tab_id='timeline', id='tab-timeline'),
                         dbc.Tab(label=t('tab.map', lang), tab_id='map', id='tab-map')],
                        id='view-tabs', active_tab='tree',
                        style={'flex': '1', 'borderBottom': 'none'},
                    ),
                    # Shown on the Timeline and Map tabs only (see show_pane).
                    html.Div(id='year-controls', style={'display': 'none'}, children=[
                        html.Span(t('years.label', lang), id='lbl-years', style={'fontSize': '0.75rem', 'color': '#aaaaaa',
                                                  'marginRight': '8px'}),
                        html.Div(dcc.RangeSlider(
                            id='year-slider', min=data.year_bounds[0], max=data.year_bounds[1], step=1,
                            value=list(data.year_bounds), allowCross=False, updatemode='mouseup',
                            marks=None, tooltip=None), style={'width': '260px', 'paddingTop': '12px'}),
                        html.Span(id='year-label', style={'fontSize': '0.78rem', 'marginLeft': '10px',
                                                          'minWidth': '92px'}),
                    ]),
                    dbc.Button(t('btn.family_mode', lang), id='family-mode-btn', size='sm',
                               color='info', outline=True,
                               style={'display': 'none', 'marginRight': '12px'}),
                ], style={'display': 'flex', 'alignItems': 'center', 'height': TABS_HEIGHT,
                          'backgroundColor': '#16213e', 'paddingLeft': '8px', 'paddingTop': '6px'}),
                html.Div([
                    html.Div(id='pane-tree', style=pane_style('tree', True), children=[
                        cyto.Cytoscape(
                            id='family-graph',
                            elements=data.elements,
                            stylesheet=STYLESHEET,
                            layout=PRESET_LAYOUT,
                            style=GRAPH_STYLE,
                            minZoom=0.03,
                            maxZoom=3.0,
                            boxSelectionEnabled=False,
                            userZoomingEnabled=True,
                            userPanningEnabled=True,
                            responsive=True,
                        ),
                    ]),
                    html.Div(id='pane-timeline', style=pane_style('timeline', False), children=[
                        dcc.Graph(id='timeline-graph', config={'displaylogo': False},
                                  style={'width': '100%'}),
                        html.P(t('timeline.note', lang), id='timeline-note',
                               className='text-muted', style={'fontSize': '0.75rem', 'padding': '0 16px'}),
                    ]),
                    html.Div(id='pane-map', style=pane_style('map', False), children=[
                        dcc.Graph(id='map-graph', config={'displaylogo': False},
                                  style={'width': '100%', 'height': '100%'}),
                    ]),
                ], style={'position': 'relative', 'height': f'calc(100vh - {TABS_HEIGHT}px)'}),
            ], width=9, style={'padding': 0}),
    
        ], style={'margin': 0})],
        fluid=True,
        style={'padding': 0},
    )
