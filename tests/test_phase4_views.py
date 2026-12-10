"""Phase 4 view features: year range, per-person/branch colours, compare branches."""

from family_tree.config import PERSON_COLORS
from family_tree.views import (build_family_map, build_family_timeline, build_map, build_timeline,
                       filter_events_by_years, route_endpoints)
from tests.test_views import FAM_PLACES, ev

PLACES = dict(FAM_PLACES, Sydney={'lat': -33.87, 'lon': 151.2, 'label': 'Sydney, Australia'})


def loc(e):
    return e['place'] in PLACES


def life(pid):
    """Tula (1900) -> Leeds (1930) -> Brooklyn (1940) -> Sydney (1960), died 1980 in Sydney."""
    return [ev(pid, 0, 'BIRT', 'Born', '1900', 1900, 'Tula'),
            ev(pid, 1, 'RESI', 'Residence', '1930', 1930, 'Leeds'),
            ev(pid, 2, 'CENS', 'Census', '1940', 1940, 'Brooklyn'),
            ev(pid, 3, 'RESI', 'Residence', '1960', 1960, 'Sydney'),
            ev(pid, 4, 'DEAT', 'Died', '1980', 1980, 'Sydney'),
            ev(pid, 5, 'MARR', 'Marriage', '', None, 'Leeds')]               # undated


EVENTS = {'@A@': life('@A@')}
NAMES = {'@A@': 'Ann', '@B@': 'Bob', '@C@': 'Cy'}


# ── year range: filtering ────────────────────────────────────────────────

def test_no_range_returns_events_unchanged():
    assert filter_events_by_years(EVENTS, None) is EVENTS


def test_range_keeps_dated_events_inside_it_and_drops_undated_ones():
    out = filter_events_by_years(EVENTS, [1930, 1940])
    assert [e['type'] for e in out['@A@']] == ['RESI', 'CENS']               # bounds are inclusive
    assert filter_events_by_years(EVENTS, [1990, 2000]) == {'@A@': []}


def test_range_does_not_mutate_the_input():
    before = [dict(e) for e in EVENTS['@A@']]
    filter_events_by_years(EVENTS, [1930, 1940])
    assert EVENTS['@A@'] == before


# ── year range: map journeys ─────────────────────────────────────────────

def test_ranged_endpoints_are_first_and_last_located_event_in_range():
    inside = filter_events_by_years(EVENTS, [1925, 1945])['@A@']
    o, d, kind = route_endpoints(inside, deceased=True, located=loc, ranged=True)
    assert (o['place'], d['place']) == ('Leeds', 'Brooklyn')                 # not Tula, not Sydney
    assert kind == 'range'


def test_ranged_endpoints_need_two_events_for_a_move():
    one = filter_events_by_years(EVENTS, [1925, 1935])['@A@']
    o, d, _ = route_endpoints(one, deceased=False, located=loc, ranged=True)
    assert o['place'] == 'Leeds' and d is None
    assert route_endpoints([], False, loc, ranged=True)[:2] == (None, None)


def test_ranged_map_labels_use_the_events_and_dates():
    evs = filter_events_by_years(EVENTS, [1925, 1945])
    fig = build_map(['@A@'], NAMES, evs, PLACES, deceased={'@A@'}, ranged=True)
    labels = list(next(t for t in fig.data if t.mode == 'markers+text').text)
    assert labels == ['Residence 1930', 'Census 1940']


def test_ranged_map_with_a_single_place_in_range_is_one_labelled_marker():
    evs = filter_events_by_years(EVENTS, [1925, 1935])
    fig = build_map(['@A@'], NAMES, evs, PLACES, ranged=True)
    assert [t.mode for t in fig.data] == ['markers+text']
    assert list(fig.data[0].text) == ['Residence 1930']
    assert not any('no residence' in a.text for a in fig.layout.annotations)   # nothing is "missing"


def test_unranged_map_is_unchanged():
    fig = build_map(['@A@'], NAMES, EVENTS, PLACES, deceased={'@A@'})
    assert list(next(t for t in fig.data if t.mode == 'markers+text').text) == ['Born', 'Died']


def test_ranged_family_map_draws_only_moves_inside_the_range():
    evs = {'@A@': life('@A@'), '@B@': [e for e in life('@B@')]}
    inside = filter_events_by_years(evs, [1925, 1945])
    fig = build_family_map(NAMES, inside, PLACES, set(), ranged=True)
    markers = next(t for t in fig.data if t.mode == 'markers')
    assert sorted(c[0] for c in markers.customdata) == ['Brooklyn', 'Leeds']
    assert '2 people · 1 routes' in fig.layout.annotations[0].text
    none = build_family_map(NAMES, filter_events_by_years(evs, [1925, 1935]), PLACES, set(), ranged=True)
    assert 'geocode' in none.layout.annotations[0].text or 'No' in none.layout.annotations[0].text


# ── year range: timelines ────────────────────────────────────────────────

def test_timeline_x_axis_follows_the_year_range():
    evs = filter_events_by_years(EVENTS, [1925, 1945])
    fig = build_timeline(['@A@'], NAMES, evs, years=[1925, 1945])
    assert list(fig.layout.xaxis.range) == [1925, 1946]                      # whole final year included
    assert len([t for t in fig.data if t.mode == 'markers'][0].x) == 2


def test_timeline_with_nothing_in_the_range_says_so():
    evs = filter_events_by_years(EVENTS, [1990, 2000])
    fig = build_timeline(['@A@'], NAMES, evs, years=[1990, 2000])
    assert '1990' in fig.layout.annotations[0].text and '2000' in fig.layout.annotations[0].text


def test_family_timeline_respects_the_range():
    evs = {'@A@': life('@A@')}
    fig = build_family_timeline(NAMES, filter_events_by_years(evs, [1925, 1945]), PLACES, years=[1925, 1945])
    xs = [x for t in fig.data if t.mode == 'markers' for x in t.x]
    assert sorted(xs) == [1930.0, 1940.0] and list(fig.layout.xaxis.range) == [1925, 1946]
    assert '1925' in fig.layout.title.text


# ── colours ──────────────────────────────────────────────────────────────

def test_explicit_colours_override_the_positional_default():
    evs = {'@A@': life('@A@'), '@B@': life('@B@')}
    fig = build_timeline(['@A@', '@B@'], NAMES, evs, colors={'@A@': '#111111', '@B@': '#222222'})
    lines = {t.name: t.marker.line.color for t in fig.data if t.mode == 'markers'}
    assert lines == {'Ann': '#111111', 'Bob': '#222222'}


def test_map_uses_explicit_colours():
    fig = build_map(['@A@'], NAMES, EVENTS, PLACES, colors={'@A@': '#abcdef'})
    assert next(t for t in fig.data if t.mode == 'markers+text').marker.color == '#abcdef'
    default = build_map(['@A@'], NAMES, EVENTS, PLACES)
    assert next(t for t in default.data if t.mode == 'markers+text').marker.color == PERSON_COLORS[0]


# ── compare branches ─────────────────────────────────────────────────────

BRANCH_EVENTS = {
    '@A@': life('@A@'),
    '@B@': [ev('@B@', 0, 'BIRT', 'Born', '1910', 1910, 'Tula'), ev('@B@', 1, 'RESI', 'Residence', '1950', 1950, 'Brooklyn')],
    '@C@': [ev('@C@', 0, 'BIRT', 'Born', '1915', 1915, 'Leeds'), ev('@C@', 1, 'RESI', 'Residence', '1955', 1955, 'Sydney')],
}
GROUPS = [('Ann line', '#4CC9F0', ['@A@', '@B@']), ('Cy line', '#F72585', ['@C@'])]


def test_timeline_groups_add_a_legend_and_keep_branch_rows_together():
    fig = build_timeline(['@A@', '@B@', '@C@'], NAMES, BRANCH_EVENTS,
                         colors={'@A@': '#4CC9F0', '@B@': '#4CC9F0', '@C@': '#F72585'}, groups=GROUPS)
    legend = {t.name: t.marker.color for t in fig.data if t.showlegend is not False}
    assert legend == {'Ann line': '#4CC9F0', 'Cy line': '#F72585'}        # not one entry per person
    assert fig.layout.showlegend is True
    order = list(fig.layout.yaxis.categoryarray)[::-1]                     # plotted top to bottom
    assert [o.split(' (')[0] for o in order] == ['Ann', 'Bob', 'Cy']


def test_timeline_without_groups_has_no_legend():
    assert build_timeline(['@A@'], NAMES, EVENTS).layout.showlegend is False


def test_branch_map_draws_each_branch_in_its_colour_with_a_legend():
    fig = build_family_map(NAMES, BRANCH_EVENTS, PLACES, set(), groups=GROUPS)
    arrows = {t.line.color for t in fig.data if t.mode == 'lines'}
    assert arrows == {'#4CC9F0', '#F72585'}
    markers = {t.name: t.marker.color for t in fig.data if t.mode == 'markers' and t.showlegend is not False}
    assert markers == {'Ann line': '#4CC9F0', 'Cy line': '#F72585'}
    assert fig.layout.showlegend is True
    assert '3 people' in fig.layout.annotations[0].text and '2 branches' in fig.layout.annotations[0].text


def test_branch_map_counts_each_branch_separately():
    fig = build_family_map(NAMES, BRANCH_EVENTS, PLACES, set(), groups=GROUPS)
    ann = next(t for t in fig.data if t.mode == 'markers' and t.name == 'Ann line')
    hover = dict(zip((c[0] for c in ann.customdata), ann.hovertext, strict=True))
    assert '2 born here' in hover['Tula'] and 'Cy' not in hover['Tula']       # Cy is in the other branch


def test_branch_map_place_filter_applies_per_branch():
    fig = build_family_map(NAMES, BRANCH_EVENTS, PLACES, set(), filter_place='Sydney', groups=GROUPS)
    markers = {t.name: {c[0] for c in t.customdata}
               for t in fig.data if t.mode == 'markers' and t.showlegend is not False}
    # Ann line keeps only Ann's Tula->Sydney move (Bob's Tula->Brooklyn never touches Sydney)
    assert markers == {'Ann line': {'Tula', 'Sydney'}, 'Cy line': {'Leeds', 'Sydney'}}


def test_branch_map_skips_branches_without_a_move_and_explains_when_none_have_one():
    quiet = [('Quiet', '#00ff00', ['@Z@'])]
    fig = build_family_map(NAMES, {'@Z@': [ev('@Z@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula')]},
                           PLACES, set(), groups=quiet)
    assert 'No located moves' in fig.layout.annotations[0].text
    mixed = build_family_map(NAMES, dict(BRANCH_EVENTS, **{'@Z@': [ev('@Z@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula')]}),
                             PLACES, set(), groups=GROUPS + quiet)
    assert {t.name for t in mixed.data if t.mode == 'markers' and t.showlegend is not False} == {'Ann line', 'Cy line'}


def test_default_family_map_is_unchanged_without_groups():
    fig = build_family_map(NAMES, BRANCH_EVENTS, PLACES, set())
    assert fig.layout.showlegend is False
    assert {t.line.color for t in fig.data if t.mode == 'lines'} == {'#1d4ed8'}
