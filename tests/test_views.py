"""Tests for the Timeline / Map figure builders."""
from family_tree.views import build_timeline, build_map, decimal_year, person_color, place_people

NAMES = {'@I1@': 'Ann Lee', '@I2@': 'Bob Lee'}


def ev(pid, i, type_, label, raw, year, place, approx=False, month=None):
    return {'id': f'{pid}:{i}', 'person_id': pid, 'type': type_, 'label': label,
            'date_raw': raw, 'year': year, 'month': month, 'day': None,
            'precision': 'year', 'approximate': approx, 'place': place,
            'sort_key': (year or 9999, month or 0, 0), 'family_id': None}


EVENTS = {
    '@I1@': [ev('@I1@', 0, 'BIRT', 'Born', 'ABT 1910', 1910, 'Tula', approx=True),
             ev('@I1@', 1, 'RESI', 'Residence', '1930', 1930, 'Brooklyn'),
             ev('@I1@', 2, 'DEAT', 'Died', '1990', 1990, 'Brooklyn')],
    '@I2@': [ev('@I2@', 0, 'BIRT', 'Born', '1912', 1912, 'Tula'),
             ev('@I2@', 1, 'RESI', 'Residence', '', None, 'Nowhere')],
}
PLACES = {'Tula': {'lat': 54.2, 'lon': 37.6}, 'Brooklyn': {'lat': 40.65, 'lon': -73.95}}


def test_decimal_year_handles_partial_dates():
    assert decimal_year({'year': 1900, 'month': None, 'day': None}) == 1900
    assert 1900.4 < decimal_year({'year': 1900, 'month': 6, 'day': None}) < 1900.5
    assert decimal_year({'year': None}) is None


def test_person_color_is_stable_per_selection():
    people = ['@I1@', '@I2@']
    assert person_color(people, '@I1@') != person_color(people, '@I2@')
    assert person_color(people, '@I1@') == person_color(people, '@I1@')


def test_timeline_empty_selection_shows_prompt():
    fig = build_timeline([], NAMES, EVENTS)
    assert 'Select a person' in fig.layout.annotations[0].text


def test_timeline_marks_approximate_dates_hollow_and_keeps_raw_text():
    fig = build_timeline(['@I1@'], NAMES, EVENTS)
    markers = next(t for t in fig.data if t.mode == 'markers')
    assert markers.marker.color[0] == 'rgba(0,0,0,0)' and markers.marker.color[1] != markers.marker.color[0]
    assert 'ABT 1910' in markers.hovertext[0]
    assert markers.customdata[0][:2] == ('@I1@', 'Tula') or list(markers.customdata[0][:2]) == ['@I1@', 'Tula']


def test_timeline_place_filter_and_undated_note():
    fig = build_timeline(['@I1@', '@I2@'], NAMES, EVENTS, filter_place='Brooklyn')
    pts = [t for t in fig.data if t.mode == 'markers']
    assert len(pts) == 1 and len(pts[0].x) == 2          # only Ann's two Brooklyn events
    full = build_timeline(['@I2@'], NAMES, EVENTS)
    assert any('without a date' in a.text for a in full.layout.annotations)


def test_timeline_filter_with_no_matches_explains_itself():
    fig = build_timeline(['@I1@'], NAMES, EVENTS, filter_place='Mars')
    assert 'Mars' in fig.layout.annotations[0].text


def test_map_draws_birth_to_latest_residence_with_arrow():
    fig = build_map(['@I1@'], NAMES, EVENTS, PLACES)          # Ann: living
    line = next(t for t in fig.data if t.mode == 'lines')
    assert line.lat.count(None) == 2                            # two arrowhead strokes
    markers = next(t for t in fig.data if t.mode == 'markers+text')
    assert list(markers.text) == ['Born', 'Latest residence']
    assert [c[0] for c in markers.customdata] == ['Tula', 'Brooklyn']


def test_map_deceased_goes_to_death_place():
    fig = build_map(['@I1@'], NAMES, EVENTS, PLACES, deceased={'@I1@'})
    markers = next(t for t in fig.data if t.mode == 'markers+text')
    assert list(markers.text) == ['Born', 'Died'] and 'Died: 1990' in markers.hovertext[1]


def test_map_same_place_is_one_marker_without_arrow():
    evs = {'@I2@': [EVENTS['@I2@'][0]]}
    fig = build_map(['@I2@'], NAMES, evs, PLACES)
    assert [t.mode for t in fig.data] == ['markers+text'] and len(fig.data[0].lat) == 1


def test_map_notes_unlocated_places_and_non_residence_endpoint():
    fig = build_map(['@I1@', '@I2@'], NAMES, EVENTS, PLACES)
    assert any('without coordinates' in a.text for a in fig.layout.annotations)
    marr = {'@I1@': [EVENTS['@I1@'][0], ev('@I1@', 9, 'MARR', 'Marriage', '1935', 1935, 'Brooklyn')]}
    markers = next(t for t in build_map(['@I1@'], NAMES, marr, PLACES).data if t.mode == 'markers+text')
    assert list(markers.text)[1] == 'Latest record (marriage)'


def test_route_endpoints_prefers_birth_and_death_types():
    from family_tree.views import route_endpoints
    evs = [ev('@I1@', 0, 'BIRT', 'Born', '1900', 1900, 'A'),
           ev('@I1@', 1, 'BURI', 'Buried', '1980', 1980, 'C'),
           ev('@I1@', 2, 'DEAT', 'Died', '1979', 1979, 'B')]
    o, d, kind = route_endpoints(evs, True, lambda e: True)
    assert (o['place'], d['place'], kind) == ('A', 'B', 'died')       # death beats burial
    o, d, kind = route_endpoints(evs[:1], True, lambda e: True)
    assert d is None


def test_arrow_head_points_back_from_tip():
    from family_tree.views import _arrow
    lat, lon = _arrow(0.0, 0.0, 0.0, 10.0)                       # due east
    assert lon[1] < 10.0                                          # stops short of the marker
    assert lon[4] < lon[1] and lon[7] < lon[1]                    # both barbs trail behind the tip
    assert lat[4] * lat[7] < 0                                    # one barb each side


def test_map_without_coordinates_explains_how_to_geocode():
    fig = build_map(['@I1@'], NAMES, EVENTS, {})
    assert 'geocode' in fig.layout.annotations[0].text


def test_place_people_lists_everyone_recorded_there():
    rows = place_people('Tula', EVENTS, NAMES)
    assert [r[1] for r in rows] == ['Ann Lee', 'Bob Lee']
    assert 'ABT 1910' in rows[0][2]


def test_fit_view_accounts_for_mercator_stretch():
    from family_tree.views import fit_view
    # A route from (55.5N, 36E) to (60N, 30E) is taller than wide once mercator is applied, so
    # latitude (not longitude) must set the zoom — and both points stay inside.
    clat, clon, zoom = fit_view([55.5, 59.96], [36.0, 30.2])
    assert 56 < clat < 59 and 30 < clon < 37
    assert 5.0 < zoom < 6.5                  # degrees-only maths at 256px tiles gave ~7.2 (clipped)


def test_fit_view_single_point_and_global_span():
    from family_tree.views import fit_view
    assert fit_view([10.0], [20.0])[2] == 8.0
    assert fit_view([-40, 60], [-170, 170])[2] >= 1.0


def test_timeline_has_minimum_year_range_and_whole_year_ticks():
    fig = build_timeline(['@I2@'], NAMES, {'@I2@': [EVENTS['@I2@'][0]]})   # one dated event
    lo, hi = fig.layout.xaxis.range
    assert hi - lo >= 4 and fig.layout.xaxis.tickformat == 'd'


# ── whole-family migration ────────────────────────────────────────────────

FAM_PLACES = {
    'Tula':     {'lat': 54.2, 'lon': 37.6,   'label': 'Tula, Russia'},
    'Brooklyn': {'lat': 40.65, 'lon': -73.95, 'label': 'Brooklyn, New York, United States'},
    'Leeds':    {'lat': 53.8, 'lon': -1.55,   'label': 'Leeds, England, United Kingdom'},
}


def _person(pid, born_place, end_place, end_type='RESI', born=1900, end=1950):
    return [ev(pid, 0, 'BIRT', 'Born', str(born), born, born_place),
            ev(pid, 1, end_type, 'Residence', str(end), end, end_place)]


FAM_EVENTS = {
    '@A@': _person('@A@', 'Tula', 'Brooklyn'),
    '@B@': _person('@B@', 'Tula', 'Brooklyn', born=1905),          # same route as A
    '@C@': _person('@C@', 'Tula', 'Leeds', end_type='DEAT'),
    '@D@': [ev('@D@', 0, 'BIRT', 'Born', '1910', 1910, 'Tula')],   # never moved
}
FAM_NAMES = {'@A@': 'Anna Roe', '@B@': 'Anna Roe', '@C@': 'Cy Roe', '@D@': 'Dee Roe'}


def test_row_labels_are_unique_for_relatives_sharing_a_name():
    from family_tree.views import row_labels
    labels = row_labels(['@A@', '@B@'], FAM_NAMES, FAM_EVENTS, with_year=True)
    assert len(set(labels.values())) == 2
    assert labels['@A@'] == 'Anna Roe (b. 1900)'
    twins = dict(FAM_EVENTS, **{'@E@': _person('@E@', 'Tula', 'Leeds')})   # same name AND birth year as A
    both = row_labels(['@A@', '@E@'], dict(FAM_NAMES, **{'@E@': 'Anna Roe'}), twins, with_year=True)
    assert len(set(both.values())) == 2 and both['@E@'].endswith('[E]')


def test_timeline_keeps_same_named_people_on_separate_rows():
    fig = build_timeline(['@A@', '@B@'], FAM_NAMES, FAM_EVENTS)
    ys = {y for t in fig.data if t.mode == 'markers' for y in t.y}
    assert len(ys) == 2


def test_family_migrants_need_two_located_places():
    from family_tree.views import family_migrants
    assert family_migrants(FAM_EVENTS, FAM_PLACES) == ['@A@', '@C@', '@B@']   # oldest first
    assert family_migrants(FAM_EVENTS, {}) == []


def test_family_timeline_has_one_row_per_mover_coloured_by_country():
    from family_tree.views import build_family_timeline
    fig = build_family_timeline(FAM_NAMES, FAM_EVENTS, FAM_PLACES)
    countries = {t.name for t in fig.data if t.mode == 'markers'}
    assert countries == {'Russia', 'United States', 'United Kingdom'}
    rows = {y for t in fig.data if t.mode == 'markers' for y in t.y}
    assert len(rows) == 3                                   # D never moved; two Annas stay distinct


def test_family_timeline_place_filter_keeps_only_people_there():
    from family_tree.views import build_family_timeline
    fig = build_family_timeline(FAM_NAMES, FAM_EVENTS, FAM_PLACES, filter_place='Leeds')
    rows = {y for t in fig.data if t.mode == 'markers' for y in t.y}
    assert rows == {'Cy Roe (b. 1900)'} and 'Leeds' in fig.layout.title.text


def test_family_map_groups_people_by_route_and_scales_width():
    from family_tree.views import build_family_map
    fig = build_family_map(FAM_NAMES, FAM_EVENTS, FAM_PLACES, deceased={'@C@'})
    lines = sorted((t.line.width, t) for t in fig.data if t.mode == 'lines')
    assert [w for w, _ in lines] == [2, 3.5]                 # Leeds (1 person), Brooklyn (2 people)
    markers = next(t for t in fig.data if t.mode == 'markers')
    assert sorted(c[0] for c in markers.customdata) == ['Brooklyn', 'Leeds', 'Tula']
    assert '3 people · 2 routes' in fig.layout.annotations[0].text
    tula = list(markers.hovertext)[list(c[0] for c in markers.customdata).index('Tula')]
    assert '3 born here' in tula                              # A, B, C — D never moved


def test_family_map_filter_and_empty_states():
    from family_tree.views import build_family_map
    fig = build_family_map(FAM_NAMES, FAM_EVENTS, FAM_PLACES, set(), filter_place='Leeds')
    assert '1 people · 1 routes' in fig.layout.annotations[0].text
    assert 'geocode' in build_family_map(FAM_NAMES, FAM_EVENTS, {}, set()).layout.annotations[0].text
