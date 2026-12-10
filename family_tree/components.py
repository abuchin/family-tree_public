"""Small UI building blocks shared by the layout and the callbacks."""
from __future__ import annotations
from dash import html

from .gedcom_parser import UNKNOWN
from .graph_builder import lifespan_text
from .i18n import display_date, t

# The three views are stacked in the same area and toggled with ``visibility``
# (not ``display``) so each keeps its real size — Plotly and Cytoscape both
# misrender inside ``display: none``.  A callback's returned ``style`` replaces
# the whole prop, so the base positioning must be part of every returned value.
PANE_BASE = {'position': 'absolute', 'top': 0, 'left': 0, 'right': 0, 'bottom': 0,
             'backgroundColor': '#1a1a2e'}
PANE_EXTRA = {'tree': {}, 'timeline': {'overflowY': 'auto'}, 'map': {}}


def pane_style(pane: str, active: bool) -> dict:
    return {**PANE_BASE, **PANE_EXTRA[pane],
            'visibility': 'visible' if active else 'hidden', 'zIndex': 1 if active else 0}


def person_name(data: dict, lang: str = 'en') -> str:
    """The person's display name in *lang* (with the maiden name, as on the node)."""
    name = (data.get('full_name_ru') if lang == 'ru' else None) or data.get('full_name') or UNKNOWN
    return t('unknown', lang) if name == UNKNOWN else name


def _when_where(date: str, place: str, lang: str) -> str:
    return f'{display_date(date, lang)} {place}'.strip() if (date or place) else ''


def info_card(data: dict, lang: str = 'en') -> html.Div:
    """Build the sidebar info panel for a clicked person node, worded for *lang*."""
    photo = data.get('photo_url', '')
    photo_el = html.Img(
        src=photo,
        style={
            'width':        '100%',
            'borderRadius': '6px',
            'marginBottom': '10px',
            'objectFit':    'cover',
            'maxHeight':    '220px',
        }
    ) if photo else None

    sex_label = t({'M': 'sex.M', 'F': 'sex.F'}.get(data.get('sex', ''), 'unknown'), lang)
    if 'birth_year' in data or 'death_year' in data:
        lifespan = lifespan_text(data.get('birth_year'), data.get('death_year'), lang)
    else:
        lifespan = data.get('lifespan', '?')

    birth = _when_where(data.get('birth_date', ''), data.get('birth_place', ''), lang) \
        if 'birth_date' in data else data.get('birth_info', '')
    death = _when_where(data.get('death_date', ''), data.get('death_place', ''), lang) \
        if 'death_date' in data else data.get('death_info', '')
    maiden = (data.get('maiden_name_ru') if lang == 'ru' else None) or data.get('maiden_name')

    rows = []
    for label_key, value in (('card.born', birth), ('card.died', death),
                             ('card.occupation', data.get('occupation')),
                             ('card.maiden', maiden)):
        if value:
            rows.append(html.P([html.Strong(t(label_key, lang) + ' '), value],
                               className='mb-1', style={'fontSize': '0.85rem'}))

    return html.Div([
        photo_el,
        html.H5(person_name(data, lang),
                style={'fontSize': '1rem', 'fontWeight': '600', 'marginBottom': '2px'}),
        html.P(f'{sex_label} · {lifespan}',
               className='text-muted mb-2', style={'fontSize': '0.82rem'}),
        *rows,
    ])


def default_info_panel(lang: str = 'en') -> html.Div:
    return html.Div([
        html.P(t('panel.empty', lang),
               className='text-muted', style={'fontSize': '0.85rem'}),
    ])


def swatch(color: str) -> html.Span:
    return html.Span(style={'display': 'inline-block', 'width': 12, 'height': 12,
                            'borderRadius': 6, 'backgroundColor': color,
                            'marginRight': 6, 'verticalAlign': 'middle'})
