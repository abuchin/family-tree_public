"""Plotly figure builders for the Timeline and Map views.

Both are pure functions of (selected people, their events, the place lookup),
so they are easy to test.  One colour per person is used across every view;
``person_color`` is the single source of truth for that assignment.

Dates are never rewritten: approximate dates ("ABT 1910") appear as written
in the hover text and are drawn with hollow markers.  Lines on the map join
consecutive *known* events; the real route between them is unknown.
"""
from __future__ import annotations
import math
import plotly.graph_objects as go

from .config import PERSON_COLORS
from .i18n import t

BG = 'rgba(0,0,0,0)'
FG = '#d8dee9'
GRID = 'rgba(255,255,255,0.08)'

EVENT_SYMBOLS = {
    'BIRT': 'star', 'DEAT': 'x', 'BURI': 'x', 'CREM': 'x', 'MARR': 'diamond',
    'DIV': 'diamond-open', 'ENGA': 'diamond', 'RESI': 'circle', 'CENS': 'square',
    'IMMI': 'triangle-down', 'EMIG': 'triangle-up', 'NATU': 'pentagon',
    'OCCU': 'hexagon', 'EVEN': 'circle-open',
}


def person_color(people: list[str], person_id: str) -> str:
    """Stable colour for a person within the current selection."""
    try:
        return PERSON_COLORS[people.index(person_id) % len(PERSON_COLORS)]
    except ValueError:
        return PERSON_COLORS[0]


def decimal_year(ev: dict) -> float | None:
    """Position of an event on a continuous year axis (None if undated)."""
    if ev.get('year') is None:
        return None
    return ev['year'] + ((ev.get('month') or 1) - 1) / 12 + ((ev.get('day') or 1) - 1) / 365


def filter_events_by_years(events: dict[str, list[dict]], years) -> dict[str, list[dict]]:
    """Keep only events dated inside ``[lo, hi]`` (inclusive); undated events are dropped.

    ``years`` of ``None`` means "all years" and returns *events* itself.  The input
    is never modified.
    """
    if not years:
        return events
    lo, hi = years
    return {pid: [e for e in evs if e['year'] is not None and lo <= e['year'] <= hi]
            for pid, evs in events.items()}


def _range_label(e: dict) -> str:
    """Marker label inside a year range, e.g. ``'Residence 1930'`` (date as written)."""
    return f'{e["label"]} {e["date_raw"]}'.strip()


def _hover(ev: dict, name: str, lang: str = 'en') -> str:
    date = ev['date_raw'] or t('date.unknown', lang)
    place = ev['place'] or t('place.unknown', lang)
    return f'<b>{name}</b><br>{ev["label"]}<br>{date}<br>{place}'


def _empty(message: str, height: int | None = None) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font={'size': 15, 'color': FG},
                       xref='paper', yref='paper', x=0.5, y=0.5)
    fig.update_layout(template='plotly_dark', paper_bgcolor=BG, plot_bgcolor=BG,
                      xaxis={'visible': False}, yaxis={'visible': False},
                      height=height, margin={'l': 0, 'r': 0, 't': 0, 'b': 0})
    return fig


# ── Timeline ──────────────────────────────────────────────────────────────

def row_labels(people: list[str], names: dict[str, str], events: dict[str, list[dict]],
               with_year: bool = False, lang: str = 'en') -> dict[str, str]:
    """Unique y-axis label per person (Plotly merges rows that share a label).

    Several relatives often share a name, so duplicates get the birth year and,
    if still ambiguous, a short id.
    """
    def first_year(pid: str) -> int | None:
        # Only a real birth: a first record that is a marriage or death must not
        # be shown as "b. YEAR".  People without one are told apart by id.
        return next((e['year'] for e in events.get(pid, [])
                     if e['type'] == 'BIRT' and e['year'] is not None), None)

    labels, seen = {}, set()
    for pid in people:
        name = names.get(pid, pid)
        year = first_year(pid)
        label = f'{name} ({t("row.born", lang)} {year})' if with_year and year else name
        if label in seen:
            label = f'{label} [{pid.strip("@")}]'
        seen.add(label)
        labels[pid] = label
    return labels


def build_timeline(people: list[str], names: dict[str, str],
                   events: dict[str, list[dict]], filter_place: str | None = None,
                   highlight_place: str | None = None, colors: dict[str, str] | None = None,
                   groups: list[tuple[str, str, list[str]]] | None = None,
                   years: list[int] | None = None, lang: str = 'en') -> go.Figure:
    """One row per selected person; events plotted in date order.

    *colors* overrides the default colour per person; *groups* (``(label, colour,
    [ids])``, used when comparing branches) adds a legend; *years* fixes the x axis
    to a year range (the events themselves should already be filtered to it).
    """
    if not people:
        return _empty(t('tl.select', lang))

    fig = go.Figure()
    labels = row_labels(people, names, events, with_year=len(people) > 1, lang=lang)
    rows = [labels[p] for p in people]
    undated = 0
    shown = 0
    for pid in people:
        name  = names.get(pid, pid)
        color = (colors or {}).get(pid) or person_color(people, pid)
        row   = labels[pid]
        evs   = events.get(pid, [])
        undated += sum(1 for e in evs if decimal_year(e) is None)
        dated = [e for e in evs if decimal_year(e) is not None]

        # Lifeline: first to last dated event, drawn behind the markers.
        if len(dated) >= 2:
            fig.add_trace(go.Scatter(
                x=[decimal_year(dated[0]), decimal_year(dated[-1])], y=[row, row],
                mode='lines', line={'color': color, 'width': 3}, opacity=0.25,
                hoverinfo='skip', showlegend=False))

        pts = [e for e in dated if not filter_place or e['place'] == filter_place]
        if not pts:
            continue
        shown += len(pts)
        fig.add_trace(go.Scatter(
            x=[decimal_year(e) for e in pts], y=[row] * len(pts), mode='markers',
            name=name, showlegend=False,           # the legend (if any) lists branches, not people
            marker={
                'size':   [16 if e['place'] and e['place'] == highlight_place else 11 for e in pts],
                'symbol': [EVENT_SYMBOLS.get(e['type'], 'circle') for e in pts],
                'color':  [BG if e['approximate'] else color for e in pts],   # hollow = approximate
                'line':   {'color': color, 'width': 2},
            },
            customdata=[[pid, e['place'], e['id']] for e in pts],
            hovertext=[_hover(e, name, lang) for e in pts], hoverinfo='text'))

    if not fig.data or shown == 0:
        if filter_place:
            msg = t('tl.empty.place', lang, place=filter_place)
        elif years:
            msg = t('tl.empty.years', lang, lo=years[0], hi=years[1])
        else:
            msg = t('tl.empty.none', lang)
        return _empty(msg)

    xs = [decimal_year(e) for p in people for e in events.get(p, [])
          if decimal_year(e) is not None and (not filter_place or e['place'] == filter_place)]
    span = max(xs) - min(xs)
    pad = max(2.0, span * 0.06)             # never zoom into a sub-year range
    x_range = [min(xs) - pad, max(xs) + pad]
    if years:                                   # the axis shows exactly the chosen years
        x_range = [years[0], years[1] + 1]
    x_width = x_range[1] - x_range[0]

    for label, colour, _ids in groups or []:    # legend entries for compared branches
        fig.add_trace(go.Scatter(x=[None], y=[None], mode='markers', name=label, legendgroup=label,
                                 marker={'color': colour, 'size': 11}, showlegend=True,
                                 hoverinfo='skip'))

    title = ''
    if filter_place:
        title = t('filtered', lang, place=filter_place)
    fig.update_layout(
        template='plotly_dark', paper_bgcolor=BG, plot_bgcolor=BG,
        font={'color': FG}, hovermode='closest', clickmode='event',
        height=max(320, 120 + 70 * len(people)),
        margin={'l': 10, 'r': 20, 't': 40 if (title or groups) else 10, 'b': 40},
        title={'text': title, 'font': {'size': 13}, 'x': 0.01},
        legend={'orientation': 'h', 'y': 1.0, 'yanchor': 'bottom', 'x': 0.01},
        xaxis={'title': t('axis.year', lang), 'gridcolor': GRID, 'zeroline': False, 'range': x_range,
               'tickformat': 'd', **({'dtick': 1} if x_width <= 12 else {})},
        yaxis={'categoryorder': 'array', 'categoryarray': list(reversed(rows)),
               'gridcolor': GRID, 'title': ''},
        showlegend=bool(groups))
    if years:
        fig.add_annotation(text=t('tl.showing_years', lang, lo=years[0], hi=years[1]),
                           xref='paper', yref='paper', x=1, y=-0.18, showarrow=False,
                           font={'size': 11, 'color': '#8a93a6'}, xanchor='right')
    elif undated:
        fig.add_annotation(text=t('tl.undated', lang, n=undated),
                           xref='paper', yref='paper', x=1, y=-0.18, showarrow=False,
                           font={'size': 11, 'color': '#8a93a6'}, xanchor='right')
    return fig


# ── Map ───────────────────────────────────────────────────────────────────

RESIDENCE_TYPES = ('RESI', 'CENS', 'IMMI', 'NATU')
DEATH_TYPES     = ('DEAT', 'BURI', 'CREM')


TILE = 512   # Plotly's map layer is MapLibre: 512 px tiles, so the world is 512 * 2**zoom px wide


def _merc(lat: float) -> float:
    """Latitude -> web-mercator y, in degrees (so spans compare with longitude)."""
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def _unmerc(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(math.radians(y))) - math.pi / 2)


def fit_view(lats: list[float], lons: list[float]) -> tuple[float, float, float]:
    """Return ``(center_lat, center_lon, zoom)`` that shows every point.

    Works in mercator space — north-south distances look ~1/cos(lat) larger on
    the map than in degrees — and assumes a conservative 900x650 px viewport so
    nothing is clipped on smaller windows.
    """
    y = [_merc(v) for v in lats]
    lat_span = max(y) - min(y)
    lon_span = max(lons) - min(lons)
    center_lat = _unmerc((max(y) + min(y)) / 2)
    center_lon = (max(lons) + min(lons)) / 2
    if max(lat_span, lon_span) < 0.01:
        return center_lat, center_lon, 8.0
    z_lon = math.log2(900 * 360 / (TILE * max(lon_span, 0.01)))
    z_lat = math.log2(650 * 360 / (TILE * max(lat_span, 0.01)))
    return center_lat, center_lon, max(1.0, min(10.0, min(z_lon, z_lat) - 0.3))


def route_endpoints(evs: list[dict], deceased: bool, located,
                    ranged: bool = False) -> tuple[dict | None, dict | None, str]:
    """Pick the two events a person's map journey runs between.

    Returns ``(origin, destination, destination_kind)`` where *located* is a
    predicate telling whether an event's place has coordinates and the kind is
    ``'died'`` or ``'lives'``.  Origin is the birth place (else the earliest
    located record); destination is the death place for someone deceased
    (burial/cremation as fallback) or the latest located residence otherwise.
    Either may be ``None``.

    With *ranged* (a year range is active, so *evs* holds only events inside it) a
    birth or death may be outside the window; the journey is simply the first and
    last located events within it, and the kind is ``'range'``.
    """
    ok = [e for e in evs if e['place'] and located(e)]
    if ranged:
        return (ok[0] if ok else None), (ok[-1] if len(ok) >= 2 else None), 'range'
    births = [e for e in ok if e['type'] == 'BIRT']
    origin = births[0] if births else (ok[0] if ok else None)

    dest, kind = None, 'lives'
    if deceased:
        kind = 'died'
        for death_type in DEATH_TYPES:
            hit = [e for e in ok if e['type'] == death_type]
            if hit:
                dest = hit[-1]
                break
    else:
        pool = [e for e in ok if e['type'] in RESIDENCE_TYPES] or \
               [e for e in ok if e['type'] not in ('BIRT',) and e is not origin]
        dated = [e for e in pool if e['year'] is not None]
        dest = dated[-1] if dated else (pool[-1] if pool else None)
    return origin, dest, kind


def _arrow(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[list, list]:
    """Polyline (lat, lon) for an arrow from point 1 to point 2, head included.

    The head is built in a longitude-corrected plane so it looks right on the
    web-mercator map; segments are separated by ``None``.
    """
    k = math.cos(math.radians((lat1 + lat2) / 2)) or 1e-6
    dx, dy = (lon2 - lon1) * k, lat2 - lat1
    dist = math.hypot(dx, dy)
    if dist == 0:
        return [lat1], [lon1]
    ux, uy = dx / dist, dy / dist
    tip = (lon1 + dx * 0.96 / k, lat1 + dy * 0.96)        # stop just short of the marker
    head = dist * 0.05
    out_lat, out_lon = [lat1, tip[1]], [lon1, tip[0]]
    for sign in (1, -1):
        ang = math.radians(155) * sign
        wx = ux * math.cos(ang) - uy * math.sin(ang)
        wy = ux * math.sin(ang) + uy * math.cos(ang)
        out_lat += [None, tip[1], tip[1] + wy * head]
        out_lon += [None, tip[0], tip[0] + wx * head / k]
    return out_lat, out_lon


def _same_place_label(origin: dict, dest: dict | None, kind: str, o_kind: str, lang: str = 'en') -> str:
    """Label for the single marker when the journey starts and ends in one place.

    With no destination found (e.g. a death recorded at a place that has no
    coordinates yet) nothing is claimed beyond the origin; otherwise the label
    follows the destination event, so a burial is never reported as a death.
    """
    if origin['type'] != 'BIRT':
        return o_kind
    if dest is None:
        return t('map.born', lang)
    if kind == 'died':
        return (t('map.born_died', lang) if dest['type'] == 'DEAT'
                else t('map.born_event', lang, event=dest['label'].lower()))
    if dest['type'] in RESIDENCE_TYPES:
        return t('map.born_latest_res', lang)
    return t('map.born_latest_record', lang, event=dest['label'].lower())


def _fit_points(lats: list[float], lons: list[float], places: dict[str, dict],
                *extra_places: str | None) -> tuple[list[float], list[float]]:
    """Journey coordinates plus any highlighted / filtered place, for fitting the view.

    A place picked on the Timeline can lie outside the route's bounds; fitting
    only the route would leave its highlight ring off-screen.
    """
    lats, lons = list(lats), list(lons)
    for p in extra_places:
        geo = places.get(p or '')
        if geo and 'lat' in geo:
            lats.append(geo['lat'])
            lons.append(geo['lon'])
    return lats, lons


def _revision(base: str, filter_place: str | None, highlight_place: str | None) -> str:
    """Plotly ``uirevision``: changes whenever the view must be re-fitted.

    Plotly keeps a panned/zoomed viewport while ``uirevision`` is unchanged, so
    the focus place has to be part of it or a refit would be ignored.
    """
    return f'{base}|{filter_place or ""}|{highlight_place or ""}'


def build_map(people: list[str], names: dict[str, str],
              events: dict[str, list[dict]], places: dict[str, dict],
              filter_place: str | None = None,
              highlight_place: str | None = None,
              deceased: set[str] | None = None,
              colors: dict[str, str] | None = None, ranged: bool = False,
              lang: str = 'en') -> go.Figure:
    """Each person's journey: birth place → arrow → where they died / now live.

    With *ranged* the events are already limited to a year range, and each journey
    is the first and last located event inside it, labelled with the event and date.
    """
    if not people:
        return _empty(t('map.select', lang))

    deceased = deceased or set()
    fig = go.Figure()
    all_lats: list[float] = []
    all_lons: list[float] = []
    unlocated = 0
    notes: list[str] = []

    def located(e: dict) -> bool:
        return bool((places.get(e['place']) or {}).get('lat') is not None)

    for idx, pid in enumerate(people):
        name  = names.get(pid, pid)
        color = (colors or {}).get(pid) or person_color(people, pid)
        evs   = events.get(pid, [])
        unlocated += sum(1 for e in evs if e['place'] and not located(e))

        origin, dest, kind = route_endpoints(evs, pid in deceased, located, ranged)
        if origin is None:
            if not ranged:
                notes.append(t('map.no_place', lang, name=name))
            continue

        jitter = 0.015 * idx            # keep overlapping relatives individually visible

        def pt(e: dict, jitter: float = jitter) -> tuple[float, float]:
            g = places[e['place']]
            return g['lat'] + jitter, g['lon'] + jitter

        o_lat, o_lon = pt(origin)
        o_kind = (_range_label(origin) if ranged
                  else t('map.born', lang) if origin['type'] == 'BIRT' else t('map.earliest', lang))
        pts = [(origin, o_kind, o_lat, o_lon)]

        if dest is not None and dest['place'] != origin['place']:
            d_lat, d_lon = pt(dest)
            if ranged:
                d_kind = _range_label(dest)
            elif kind == 'died':
                d_kind = t('map.died', lang) if dest['type'] == 'DEAT' else dest['label']
            elif dest['type'] in RESIDENCE_TYPES:
                d_kind = t('map.latest_res', lang)
            else:                           # no residence on record: say what it really is
                d_kind = t('map.latest_record', lang, event=dest['label'].lower())
            pts.append((dest, d_kind, d_lat, d_lon))
            a_lat, a_lon = _arrow(o_lat, o_lon, d_lat, d_lon)
            fig.add_trace(go.Scattermap(
                lat=a_lat, lon=a_lon, mode='lines', line={'width': 3, 'color': color},
                opacity=0.9, hoverinfo='skip', showlegend=False))
        else:
            pts[0] = (origin, o_kind if ranged else _same_place_label(origin, dest, kind, o_kind, lang),
                      o_lat, o_lon)
            if dest is None and not ranged:
                notes.append(t('map.no_death_place' if kind == 'died' else 'map.no_residence_place',
                               lang, name=name))

        for _event, _label, lat, lon in pts:
            all_lats.append(lat)
            all_lons.append(lon)
        fig.add_trace(go.Scattermap(
            lat=[p[2] for p in pts], lon=[p[3] for p in pts],
            mode='markers+text', name=name,
            text=[p[1] for p in pts], textposition='top right',
            textfont={'size': 13, 'color': '#16213e'},     # dark: the base map is light
            marker={'size': 16, 'color': color, 'opacity': 0.95},
            customdata=[[p[0]['place']] for p in pts],
            hovertext=[f'<b>{name}</b><br>{p[1]}: {p[0]["date_raw"] or t("date.unknown", lang)}'
                       f'<br>{p[0]["place"]}' for p in pts],
            hoverinfo='text'))

    if not all_lats:
        return _empty(t('map.no_located', lang))

    # Ring around a highlighted / filtered place.
    for p, colour in ((highlight_place, '#FFD166'), (filter_place, '#FF8C00')):
        geo = places.get(p or '')
        if geo and 'lat' in geo:
            fig.add_trace(go.Scattermap(
                lat=[geo['lat']], lon=[geo['lon']], mode='markers',
                marker={'size': 40, 'color': colour, 'opacity': 0.35},
                hoverinfo='skip', showlegend=False))

    c_lat, c_lon, c_zoom = fit_view(*_fit_points(all_lats, all_lons, places,
                                                 highlight_place, filter_place))
    fig.update_layout(
        map={'style': 'open-street-map',
             'center': {'lat': c_lat, 'lon': c_lon}, 'zoom': c_zoom},
        paper_bgcolor=BG, font={'color': FG}, showlegend=False, clickmode='event',
        margin={'l': 0, 'r': 0, 't': 0, 'b': 0},
        uirevision=_revision(','.join(people), filter_place, highlight_place))
    footer = notes[:]
    if unlocated:
        footer.append(t('map.unlocated', lang, n=unlocated))
    if footer:
        fig.add_annotation(text='<br>'.join(footer),
                           xref='paper', yref='paper', x=0.01, y=0.01, showarrow=False,
                           bgcolor='rgba(22,33,62,0.85)', font={'size': 11, 'color': FG},
                           xanchor='left', yanchor='bottom', align='left')
    return fig


def place_people(place: str, events: dict[str, list[dict]],
                 names: dict[str, str], lang: str = 'en') -> list[tuple[str, str, str]]:
    """Everyone recorded at *place*: ``[(person_id, name, 'Residence 1930'), ...]``."""
    out = []
    for pid, evs in events.items():
        for e in evs:
            if e['place'] == place:
                when = e['date_raw'] or t('date.unknown', lang)
                out.append((pid, names.get(pid, pid), f'{e["label"]} {when}'))
    return sorted(out, key=lambda t: t[1])


# ── Whole-family migration ────────────────────────────────────────────────

OTHER_COLOR = '#8a93a6'
FLOW_COLOR  = '#1d4ed8'      # arrows on the (light) map
PLACE_COLOR = '#e11d48'


def place_country(place: str, places: dict[str, dict]) -> str:
    """Country (last part of the geocoded label) for colouring; 'Unknown' if unlocated."""
    label = (places.get(place) or {}).get('label', '')
    return label.split(',')[-1].strip() or 'Unknown'


def _country_name(country: str, lang: str) -> str:
    """Legend text for a country group.  Real country names come from the geocoder and are left
    as they are; only the two placeholder groups are translated."""
    return t({'Unknown': 'country.unknown', 'Other': 'country.other'}[country], lang) \
        if country in ('Unknown', 'Other') else country


def family_migrants(events: dict[str, list[dict]], places: dict[str, dict]) -> list[str]:
    """People with at least two distinct located places, oldest first."""
    out = []
    for pid, evs in events.items():
        if len({e['place'] for e in evs if e['place'] and 'lat' in (places.get(e['place']) or {})}) >= 2:
            first = next((e['year'] for e in evs if e['year'] is not None), None)
            out.append((first if first is not None else 9999, pid))
    return [pid for _, pid in sorted(out)]


def build_family_timeline(names: dict[str, str], events: dict[str, list[dict]],
                          places: dict[str, dict], filter_place: str | None = None,
                          highlight_place: str | None = None,
                          years: list[int] | None = None, lang: str = 'en') -> go.Figure:
    """Everyone who moved: one row each, events coloured by country.

    *years* fixes the x axis to a year range (events should already be filtered to it).
    """
    pids = family_migrants(events, places)
    if filter_place:
        pids = [p for p in pids if any(e['place'] == filter_place for e in events[p])]
    if not pids:
        if years:
            return _empty(t('fam.empty.years', lang, lo=years[0], hi=years[1]))
        return _empty(t('fam.empty.none', lang))

    def plotted(pid: str) -> list[dict]:
        return [e for e in events[pid] if decimal_year(e) is not None
                and 'lat' in (places.get(e['place']) or {})]

    counts: dict[str, int] = {}
    for pid in pids:
        for e in plotted(pid):
            c = place_country(e['place'], places)
            counts[c] = counts.get(c, 0) + 1
    top = [c for c, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:7]]

    def colour(c: str) -> str:
        return PERSON_COLORS[top.index(c)] if c in top else OTHER_COLOR

    labels = row_labels(pids, names, events, with_year=True, lang=lang)
    fig = go.Figure()

    lx, ly = [], []
    for pid in pids:
        pts = plotted(pid)
        if len(pts) >= 2:
            lx += [decimal_year(pts[0]), decimal_year(pts[-1]), None]
            ly += [labels[pid], labels[pid], None]
    fig.add_trace(go.Scatter(x=lx, y=ly, mode='lines', line={'color': '#8a93a6', 'width': 1.5},
                             opacity=0.35, hoverinfo='skip', showlegend=False))

    for country in top + (['Other'] if len(counts) > len(top) else []):
        pts = [(pid, e) for pid in pids for e in plotted(pid)
               if (place_country(e['place'], places) == country if country != 'Other'
                   else place_country(e['place'], places) not in top)
               and (not filter_place or e['place'] == filter_place)]
        if not pts:
            continue
        col = colour(country) if country != 'Other' else OTHER_COLOR
        fig.add_trace(go.Scatter(
            x=[decimal_year(e) for _, e in pts], y=[labels[pid] for pid, _ in pts],
            mode='markers', name=_country_name(country, lang),
            marker={'size': [15 if e['place'] == highlight_place else 9 for _, e in pts],
                    'symbol': [EVENT_SYMBOLS.get(e['type'], 'circle') for _, e in pts],
                    'color': [BG if e['approximate'] else col for _, e in pts],
                    'line': {'color': col, 'width': 2}},
            customdata=[[pid, e['place'], e['id']] for pid, e in pts],
            hovertext=[_hover(e, names.get(pid, pid), lang) for pid, e in pts], hoverinfo='text'))

    title = t('fam.title', lang, n=len(pids))
    if filter_place:
        title = t('fam.title_filtered', lang, place=filter_place, people=t('count.people', lang, n=len(pids)))
    if years:
        title += f' · {years[0]}–{years[1]}'
    fig.update_layout(
        template='plotly_dark', paper_bgcolor=BG, plot_bgcolor=BG, font={'color': FG},
        hovermode='closest', clickmode='event',
        height=max(420, 110 + 19 * len(pids)),
        margin={'l': 10, 'r': 20, 't': 60, 'b': 40},
        title={'text': title, 'font': {'size': 13}, 'x': 0.01},
        legend={'orientation': 'h', 'y': 1.0, 'yanchor': 'bottom', 'x': 0.01},
        xaxis={'title': t('axis.year', lang), 'gridcolor': GRID, 'zeroline': False, 'tickformat': 'd',
               **({'range': [years[0], years[1] + 1]} if years else {})},
        yaxis={'categoryorder': 'array', 'categoryarray': [labels[p] for p in reversed(pids)],
               'gridcolor': GRID, 'title': '', 'tickfont': {'size': 10}},
        showlegend=True)
    return fig


def build_family_map(names: dict[str, str], events: dict[str, list[dict]],
                     places: dict[str, dict], deceased: set[str],
                     filter_place: str | None = None,
                     highlight_place: str | None = None,
                     ranged: bool = False,
                     groups: list[tuple[str, str, list[str]]] | None = None,
                     years: list[int] | None = None, lang: str = 'en') -> go.Figure:
    """Everyone's birth -> death/latest-residence move, grouped by route.

    One arrow per distinct route; thicker when more people took it.  Markers
    are sized by how many people were born / ended up at that place.

    *groups* (``(label, colour, [ids])``) compares branches: each branch gets its
    own arrows and markers in its colour, counted separately, plus a legend.
    With *ranged* the events are already limited to a year range and each move is
    the first and last located event inside it.
    """
    def located(e: dict) -> bool:
        return 'lat' in (places.get(e['place']) or {})

    named = groups is not None
    spec = groups if named else [(None, FLOW_COLOR, list(events))]

    shown = []           # (label, colour, flows, born, ended) for groups that have a move
    for label, colour, ids in spec:
        flows: dict[tuple[str, str], list[str]] = {}
        for pid in dict.fromkeys(ids):
            evs = events.get(pid)
            if not evs:
                continue
            o, d, _ = route_endpoints(evs, pid in deceased, located, ranged)
            if o is None or d is None or o['place'] == d['place']:
                continue
            flows.setdefault((o['place'], d['place']), []).append(pid)
        if filter_place:
            flows = {k: v for k, v in flows.items() if filter_place in k}
        if not flows:
            continue
        # Marker counts and name lists describe only the routes actually drawn.
        born: dict[str, list[str]] = {}
        ended: dict[str, list[str]] = {}
        for (op, dp), pids in flows.items():
            born.setdefault(op, []).extend(pids)
            ended.setdefault(dp, []).extend(pids)
        shown.append((label, colour, flows, born, ended))

    if not shown:
        if years:
            return _empty(t('fam.empty.years', lang, lo=years[0], hi=years[1]))
        return _empty(t('fam.empty.none', lang))

    def width(n: int) -> float:
        return 2 if n == 1 else 3.5 if n < 4 else 5.5 if n < 10 else 8

    fig = go.Figure()
    all_lats: list[float] = []
    all_lons: list[float] = []
    n_people = n_routes = 0
    for gi, (label, colour, flows, born, ended) in enumerate(shown):
        buckets: dict[float, tuple[list, list]] = {}
        used: set[str] = set()
        for (op, dp), pids in flows.items():
            a, b = places[op], places[dp]
            lat, lon = _arrow(a['lat'], a['lon'], b['lat'], b['lon'])
            lats, lons = buckets.setdefault(width(len(pids)), ([], []))
            lats += lat + [None]
            lons += lon + [None]
            used.update((op, dp))
        for w, (lats, lons) in sorted(buckets.items()):
            fig.add_trace(go.Scattermap(lat=lats, lon=lons, mode='lines',
                                        line={'width': w, 'color': colour}, opacity=0.55,
                                        hoverinfo='skip', showlegend=False))
        order = sorted(used)
        jitter = 0.02 * gi if named else 0.0        # keep branches sharing a place visible
        hover = []
        for p in order:
            b, e = born.get(p, []), ended.get(p, [])
            sample = ', '.join(names.get(x, x) for x in (b + e)[:5])
            head = f'{label}: ' if named else ''
            hover.append(f'<b>{p}</b><br>{head}{t("fam.hover", lang, born=len(b), ended=len(e))}'
                         f'<br>{sample}{"…" if len(b) + len(e) > 5 else ""}')
        lats_m = [places[p]['lat'] + jitter for p in order]
        lons_m = [places[p]['lon'] + jitter for p in order]
        all_lats += lats_m
        all_lons += lons_m
        fig.add_trace(go.Scattermap(
            lat=lats_m, lon=lons_m, mode='markers', name=label or t('fam.places', lang),
            showlegend=named,
            marker={'size': [min(34, 9 + 4 * math.sqrt(len(born.get(p, [])) + len(ended.get(p, []))))
                             for p in order],
                    'color': colour if named else PLACE_COLOR, 'opacity': 0.8},
            customdata=[[p] for p in order], hovertext=hover, hoverinfo='text'))
        n_people += sum(len(v) for v in flows.values())
        n_routes += len(flows)

    for p, ring in ((highlight_place, '#FFD166'), (filter_place, '#FF8C00')):
        geo = places.get(p or '')
        if geo and 'lat' in geo:
            fig.add_trace(go.Scattermap(
                lat=[geo['lat']], lon=[geo['lon']], mode='markers',
                marker={'size': 40, 'color': ring, 'opacity': 0.35},
                hoverinfo='skip', showlegend=False))

    c_lat, c_lon, c_zoom = fit_view(*_fit_points(all_lats, all_lons, places,
                                                 highlight_place, filter_place))
    base = ('branches:' + '|'.join(g[0] for g in shown)) if named else 'family'
    fig.update_layout(
        map={'style': 'open-street-map', 'center': {'lat': c_lat, 'lon': c_lon}, 'zoom': c_zoom},
        paper_bgcolor=BG, font={'color': FG}, showlegend=named, clickmode='event',
        legend={'x': 0.01, 'y': 0.99, 'bgcolor': 'rgba(22,33,62,0.85)', 'font': {'color': FG}},
        margin={'l': 0, 'r': 0, 't': 0, 'b': 0},
        uirevision=_revision(base + (f'@{years[0]}-{years[1]}' if years else ''),
                             filter_place, highlight_place))
    scope = (t('fam.scope.branches', lang, n=len(shown)) if named else
             (t('fam.scope.years', lang) if ranged else t('fam.scope.default', lang)))
    fig.add_annotation(
        text=t('fam.summary', lang, people=t('count.people', lang, n=n_people),
               routes=t('count.routes', lang, n=n_routes), scope=scope),
        xref='paper', yref='paper', x=0.01, y=0.01, showarrow=False, bgcolor='rgba(22,33,62,0.85)',
        font={'size': 11, 'color': FG}, xanchor='left', yanchor='bottom')
    return fig
