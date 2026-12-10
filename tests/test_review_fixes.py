"""Regression tests for the pull-request review comments (one section per comment)."""
import pytest

from family_tree.gedcom_parser import Event, Family, Individual
from family_tree.events import build_person_events
from family_tree.places import candidate_queries, geocode_missing, geocode_place
from family_tree.views import (build_family_map, build_map, fit_view, row_labels)
from tests.test_views import FAM_PLACES, ev


# ── 1. corrections must also fix the BIRT event shown on the Timeline ────────

def test_correction_updates_birth_event():
    from family_tree import corrections
    ind = Individual(id='@I1@', full_name='Ann', birth_date='1920', birth_year=1920,
                     birth_place='Leeds', events=[Event(type='BIRT', date='1920', place='Leeds',
                                                        person_id='@I1@')])
    fix = corrections.Corrections(individuals={'@I1@': (1875, 'ABT 1875', 'placeholder year')})
    inds, fams, _ = corrections.apply({'@I1@': ind}, {}, fix)
    birth = build_person_events(inds, fams)['@I1@'][0]
    assert birth['date_raw'] == 'ABT 1875' and birth['year'] == 1875 and birth['approximate']
    assert birth['place'] == 'Leeds'                      # place is untouched


def test_clearing_a_birth_date_clears_the_event_date_too():
    from family_tree import corrections
    ind = Individual(id='@I1@', full_name='Ann', birth_date='1920', birth_year=1920,
                     events=[Event(type='BIRT', date='1920', place='Leeds', person_id='@I1@')])
    fix = corrections.Corrections(individuals={'@I1@': (None, '', 'bad year')})
    inds, fams, _ = corrections.apply({'@I1@': ind}, {}, fix)
    birth = build_person_events(inds, fams)['@I1@'][0]
    assert birth['date_raw'] == '' and birth['year'] is None and birth['place'] == 'Leeds'


def test_correction_creates_birth_event_when_none_was_recorded():
    from family_tree import corrections
    ind = Individual(id='@I1@', full_name='Ann', birth_place='Leeds')
    fix = corrections.Corrections(individuals={'@I1@': (1900, '1900', 'known')})
    inds, fams, _ = corrections.apply({'@I1@': ind}, {}, fix)
    births = [e for e in build_person_events(inds, fams)['@I1@'] if e['type'] == 'BIRT']
    assert len(births) == 1 and births[0]['year'] == 1900


# ── 2. place-filter roster must not depend on a focused person ───────────────

def test_place_roster_shows_without_a_focused_person(dash_call):
    sel = {'people': [], 'focus': None, 'filter_place': 'Brooklyn, New York, USA',
           'highlight_place': None, 'family_mode': True}
    _, out = dash_call('info-panel.children', [sel], 'selection.data')
    text = str(out['info-panel']['children'])
    assert 'Recorded here' in text and 'Jakub Kowal' in text
    assert out['filter-bar']['style']['display'] == 'block'
    assert 'Brooklyn' in out['filter-text']['children']
    assert out['panel-actions']['style']['display'] == 'none'     # no person -> no Timeline/Map buttons


# ── 3. only compatible duplicates are merged ─────────────────────────────────

def _indi(pid, *events):
    return Individual(id=pid, full_name=pid, events=[Event(person_id=pid, **e) for e in events])


def test_undated_events_in_different_places_are_both_kept():
    inds = {'@I1@': _indi('@I1@', dict(type='RESI', place='Leeds'), dict(type='RESI', place='Hull'))}
    places = {e['place'] for e in build_person_events(inds, {})['@I1@']}
    assert places == {'Leeds', 'Hull'}


def test_undated_marriages_of_different_families_are_both_kept():
    inds = {'@I1@': Individual(id='@I1@', full_name='A'), '@I2@': Individual(id='@I2@', full_name='B'),
            '@I3@': Individual(id='@I3@', full_name='C')}
    fams = {'@F1@': Family(id='@F1@', husband_id='@I1@', wife_id='@I2@',
                           events=[Event(type='MARR', place='Leeds', family_id='@F1@')]),
            '@F2@': Family(id='@F2@', husband_id='@I1@', wife_id='@I3@',
                           events=[Event(type='MARR', place='Hull', family_id='@F2@')])}
    marr = [e for e in build_person_events(inds, fams)['@I1@'] if e['type'] == 'MARR']
    assert {(e['family_id'], e['place']) for e in marr} == {('@F1@', 'Leeds'), ('@F2@', 'Hull')}


def test_true_duplicates_are_still_merged_and_keep_the_known_place():
    inds = {'@I1@': _indi('@I1@', dict(type='RESI', date='1930', place='Leeds'),
                          dict(type='RESI', date='1930', place='Leeds'),
                          dict(type='RESI', date='1930'))}                    # same event, place unknown
    resi = build_person_events(inds, {})['@I1@']
    assert len(resi) == 1 and resi[0]['place'] == 'Leeds'


def test_individual_marriage_copy_merges_with_family_marriage():
    inds = {'@I1@': _indi('@I1@', dict(type='MARR', date='1932', place='Brooklyn')),
            '@I2@': Individual(id='@I2@', full_name='B')}
    fams = {'@F1@': Family(id='@F1@', husband_id='@I1@', wife_id='@I2@',
                           events=[Event(type='MARR', date='1932', family_id='@F1@')])}
    marr = [e for e in build_person_events(inds, fams)['@I1@'] if e['type'] == 'MARR']
    assert len(marr) == 1 and marr[0]['place'] == 'Brooklyn' and marr[0]['family_id'] == '@F1@'


# ── 4. numbered (street) components are removed from every position ──────────

@pytest.mark.parametrize('place', [
    'St James Hospital, 12 Main St, Leeds, UK',
    'Leeds General, Apt 12, Leeds, UK 11230',
    'Old Mill, 18, Marlow Terrace, Hartley, Durham, England',
])
def test_no_query_ever_contains_a_numbered_component(place):
    queries = candidate_queries(place)
    assert queries and not any(any(ch.isdigit() for ch in q) for q in queries)
    assert not any('Main St' in q or 'Apt' in q for q in queries)


def test_postal_codes_are_stripped_but_the_place_name_is_kept():
    assert candidate_queries('Springfield, Illinois 62704-1234, USA')[0] == 'Springfield, Illinois, USA'
    assert candidate_queries('Brooklyn, NY 11229')[0] == 'Brooklyn, NY'


def test_street_address_never_reaches_the_fetch_function():
    seen = []
    geocode_place('St James Hospital, 12 Main St, Leeds, UK',
                  fetch=lambda q: seen.append(q) or [], sleep=lambda s: None)
    assert seen and not any('12' in q or 'Main' in q for q in seen)


# ── 5. failed requests are rate-limited too ──────────────────────────────────

def test_delay_is_applied_even_when_the_request_raises():
    sleeps = []

    def boom(q):
        raise OSError('HTTP 429')

    places = {}
    geocode_missing(['Leeds, UK', 'Hull, UK'], places, fetch=boom, sleep=sleeps.append)
    assert len(sleeps) == 2 and all(s >= 1.0 for s in sleeps)       # one pause per failed request
    assert places == {}                                              # failures are retried next run


# ── 6. row labels use only a real birth year ─────────────────────────────────

def test_row_label_is_not_given_a_birth_year_from_a_marriage_or_death():
    events = {'@A@': [ev('@A@', 0, 'MARR', 'Marriage', '1930', 1930, 'Leeds')],
              '@B@': [ev('@B@', 0, 'DEAT', 'Died', '1980', 1980, 'Leeds')],
              '@C@': [ev('@C@', 0, 'BIRT', 'Born', '1900', 1900, 'Leeds')]}
    names = {'@A@': 'Ann', '@B@': 'Bob', '@C@': 'Cy'}
    labels = row_labels(['@A@', '@B@', '@C@'], names, events, with_year=True)
    assert labels == {'@A@': 'Ann', '@B@': 'Bob', '@C@': 'Cy (b. 1900)'}


def test_same_name_without_birth_years_is_still_told_apart():
    events = {'@A@': [ev('@A@', 0, 'MARR', 'Marriage', '1930', 1930, 'Leeds')],
              '@B@': [ev('@B@', 0, 'DEAT', 'Died', '1980', 1980, 'Leeds')]}
    labels = row_labels(['@A@', '@B@'], {'@A@': 'Sam', '@B@': 'Sam'}, events, with_year=True)
    assert len(set(labels.values())) == 2


# ── 7. don't claim a death place that is unknown ─────────────────────────────

def _labels(fig):
    return list(next(t for t in fig.data if t.mode == 'markers+text').text)


def test_deceased_without_a_located_death_is_labelled_born_only():
    events = {'@A@': [ev('@A@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula'),
                      ev('@A@', 1, 'DEAT', 'Died', '1950', 1950, 'Nowhere')]}   # death place has no coordinates
    fig = build_map(['@A@'], {'@A@': 'Ann'}, events, FAM_PLACES, deceased={'@A@'})
    assert _labels(fig) == ['Born']
    assert any('no death place' in a.text for a in fig.layout.annotations)


@pytest.mark.parametrize('etype,label,expected', [
    ('DEAT', 'Died', 'Born and died'),
    ('BURI', 'Buried', 'Born, buried'),
])
def test_same_place_label_follows_the_destination_event(etype, label, expected):
    events = {'@A@': [ev('@A@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula'),
                      ev('@A@', 1, etype, label, '1950', 1950, 'Tula')]}
    fig = build_map(['@A@'], {'@A@': 'Ann'}, events, FAM_PLACES, deceased={'@A@'})
    assert _labels(fig) == [expected]


def test_living_person_still_at_birth_place_uses_the_destination_label():
    events = {'@A@': [ev('@A@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula'),
                      ev('@A@', 1, 'RESI', 'Residence', '1950', 1950, 'Tula')]}
    assert _labels(build_map(['@A@'], {'@A@': 'Ann'}, events, FAM_PLACES)) == ['Born and latest residence']


# ── 8. highlighted / filtered places must stay in view ───────────────────────

FAR = dict(FAM_PLACES, Sydney={'lat': -33.87, 'lon': 151.2, 'label': 'Sydney, Australia'})
ROUTE = {'@A@': [ev('@A@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula'),
                 ev('@A@', 1, 'RESI', 'Residence', '1930', 1930, 'Leeds'),
                 ev('@A@', 2, 'CENS', 'Census', '1940', 1940, 'Sydney')]}


def test_highlight_outside_the_route_widens_the_view_and_refreshes_it():
    names = {'@A@': 'Ann'}
    plain = build_map(['@A@'], names, {'@A@': ROUTE['@A@'][:2]}, FAR)
    out = build_map(['@A@'], names, {'@A@': ROUTE['@A@'][:2]}, FAR, highlight_place='Sydney')
    assert out.layout.map.zoom < plain.layout.map.zoom               # fit now includes Sydney
    assert out.layout.uirevision != plain.layout.uirevision          # a panned viewport refreshes


def test_filter_place_is_included_in_the_family_map_fit():
    events = {'@A@': ROUTE['@A@'][:2], '@B@': [ev('@B@', 0, 'BIRT', 'Born', '1900', 1900, 'Tula'),
                                                ev('@B@', 1, 'RESI', 'Residence', '1930', 1930, 'Sydney')]}
    names = {'@A@': 'Ann', '@B@': 'Bo'}
    both = build_family_map(names, events, FAR, set())
    only = build_family_map(names, events, FAR, set(), filter_place='Leeds')
    assert only.layout.uirevision != both.layout.uirevision
    lats = [-33.87, 53.8, 54.2]
    assert both.layout.map.zoom <= fit_view(lats, [151.2, -1.55, 37.6])[2] + 1e-6


# ── 9. filtered family map counts describe only the retained routes ──────────

def test_filtered_family_map_counts_only_retained_flows():
    from tests.test_views import FAM_EVENTS, FAM_NAMES
    fig = build_family_map(FAM_NAMES, FAM_EVENTS, FAM_PLACES, deceased={'@C@'}, filter_place='Leeds')
    markers = next(t for t in fig.data if t.mode == 'markers')
    hover = dict(zip((c[0] for c in markers.customdata), markers.hovertext, strict=True))
    assert set(hover) == {'Tula', 'Leeds'}                            # Brooklyn route is gone
    assert '1 born here' in hover['Tula'] and 'Anna Roe' not in hover['Tula']
    assert 'Cy Roe' in hover['Tula']
    assert '1 people · 1 routes' in fig.layout.annotations[0].text


def test_named_streets_without_numbers_are_dropped_too():
    q = candidate_queries("Old Mill, Marlow Terrace, Hartley, Durham, England")
    assert q[0] == 'Old Mill, Hartley, Durham, England' and not any('Marlow' in x for x in q)
    # "St" as in Saint is not a street suffix
    assert candidate_queries('St James Hospital, Leeds')[0] == 'St James Hospital, Leeds'
