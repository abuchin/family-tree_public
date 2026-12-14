"""Tests for event parsing, per-person event lists and the place lookup."""
import os
import tempfile


from family_tree.gedcom_parser import parse_date, parse_gedcom
from family_tree.events import build_person_events
from family_tree.places import (candidate_queries, geocode_missing, geocode_place,
                        collect_place_names, load_places, resolved)

GED = """\
0 HEAD
0 @I1@ INDI
1 NAME Ann /Lee/
1 SEX F
1 BIRT
2 DATE ABT 1910
2 PLAC Tula, Russia
1 RESI
2 DATE 1930
2 ADDR
3 ADR2 Brooklyn, New York, USA
1 RESI
1 SOUR @S1@
2 DATA
3 DATE 1999
1 EVEN
2 TYPE MARR
2 DATE 1932
2 PLAC Brooklyn, NY
1 FAMS @F1@
0 @I2@ INDI
1 NAME Bob /Lee/
1 SEX M
1 FAMS @F1@
0 @F1@ FAM
1 HUSB @I2@
1 WIFE @I1@
1 MARR
2 DATE 1932
"""


def _parse(text):
    with tempfile.NamedTemporaryFile('w', suffix='.ged', delete=False, encoding='utf-8') as fh:
        fh.write(text)
    try:
        return parse_gedcom(fh.name)
    finally:
        os.unlink(fh.name)


def test_parse_date_keeps_raw_and_flags_approximate():
    d = parse_date('ABT 1910')
    assert d['raw'] == 'ABT 1910' and d['year'] == 1910 and d['approximate']
    assert d['precision'] == 'year'


def test_parse_date_precision():
    assert parse_date('14 SEP 1987')['precision'] == 'day'
    assert parse_date('DEC 1901')['month'] == 12
    assert parse_date('')['year'] is None
    assert parse_date('BET 1900 AND 1910')['year'] == 1900


def test_parser_captures_events_and_ignores_source_dates():
    inds, fams = _parse(GED)
    ann = inds['@I1@']
    types = [e.type for e in ann.events]
    assert types.count('RESI') == 2 and 'BIRT' in types
    assert all(e.date != '1999' for e in ann.events)      # level-3 source date
    resi = next(e for e in ann.events if e.type == 'RESI' and e.date)
    assert resi.place == 'Brooklyn, New York, USA'        # from nested ADDR
    assert [e.type for e in fams['@F1@'].events] == ['MARR']


def test_person_events_sorted_deduped_and_filtered():
    inds, fams = _parse(GED)
    ev = build_person_events(inds, fams)
    ann = ev['@I1@']
    assert [e['type'] for e in ann] == ['BIRT', 'RESI', 'MARR']   # empty RESI dropped
    marr = ann[-1]
    assert marr['place'] == 'Brooklyn, NY'        # place merged from EVEN copy
    assert marr['family_id'] == '@F1@'
    assert ann[0]['date_raw'] == 'ABT 1910'       # shown as written
    assert [e['type'] for e in ev['@I2@']] == ['MARR']   # family event on both spouses


def test_candidate_queries_strip_street_and_notes():
    assert candidate_queries('12 Main St, Leeds, UK') == ['Leeds, UK', 'UK']
    assert candidate_queries('Brooklyn (Districts 1-2), NY')[0] == 'Brooklyn, NY'
    assert candidate_queries('Тула') == ['Тула']


def test_geocode_falls_back_to_shorter_query():
    calls = []

    def fake(q):
        calls.append(q)
        return [{'lat': '1.5', 'lon': '2.5', 'display_name': q}] if q == 'Ireland' else []

    hit = geocode_place('Nowhere, Ireland', fake, sleep=lambda s: None)
    assert hit['precision'] == 'partial' and hit['lat'] == 1.5
    assert calls == ['Nowhere, Ireland', 'Ireland']


def test_geocode_missing_skips_known_and_marks_unresolved(tmp_path):
    path = str(tmp_path / 'places.json')
    places = {'Known': {'lat': 0, 'lon': 0, 'source': 'manual'}}
    geocode_missing(['Known', 'Nope'], places, path, fetch=lambda q: [], sleep=lambda s: None)
    assert places['Known']['source'] == 'manual'
    assert places['Nope'] == {'source': 'unresolved'}
    assert 'Nope' in load_places(path) and 'Nope' not in resolved(places)


def test_collect_place_names():
    inds, fams = _parse(GED)
    assert 'Tula, Russia' in collect_place_names(inds, fams)


def test_free_text_and_ids_are_never_geocoded():
    from family_tree.places import is_geocodable, clean_place
    assert not is_geocodable('married Ann Smith in the US while Joan was 6 wks')
    assert not is_geocodable('to USA (when Joan 6 wks old)?')
    assert not is_geocodable('000-00-0000 Soc Sec #')
    assert not is_geocodable('')
    assert is_geocodable('Anytown, gorod Anytown, Oblast Anytown, Russian Federation')
    assert is_geocodable('Тула')
    assert clean_place('&lt;Anyshire, England&gt;') == 'Anyshire, England'


def test_skipped_places_make_no_network_call():
    calls = []
    places = {}
    geocode_missing(['wife of John Smith?'], places,
                    fetch=lambda q: calls.append(q) or [], sleep=lambda s: None)
    assert calls == [] and places['wife of John Smith?']['source'] == 'skipped'


# ── configuration resolved at call time ─────────────────────────────────────

def test_places_path_follows_the_environment_at_call_time(monkeypatch, tmp_path):
    from family_tree.places import places_path, load_places, save_places, DEFAULT_PLACES_FILE
    monkeypatch.delenv('PLACES_FILE', raising=False)
    assert places_path() == DEFAULT_PLACES_FILE
    target = tmp_path / 'mine.json'
    monkeypatch.setenv('PLACES_FILE', str(target))
    assert places_path() == str(target)
    save_places({'X': {'lat': 1, 'lon': 2}})                 # no explicit path: uses the env var
    assert load_places() == {'X': {'lat': 1, 'lon': 2}} and target.exists()


def test_geocoder_identity_is_generic_unless_configured(monkeypatch):
    from family_tree.places import user_agent, DEFAULT_USER_AGENT
    monkeypatch.delenv('GEOCODER_USER_AGENT', raising=False)
    assert user_agent() == DEFAULT_USER_AGENT
    assert '@' not in DEFAULT_USER_AGENT and 'github' not in DEFAULT_USER_AGENT.lower()
    monkeypatch.setenv('GEOCODER_USER_AGENT', '  my-tree/2.0 (me@example.com) ')
    assert user_agent() == 'my-tree/2.0 (me@example.com)'
    monkeypatch.setenv('GEOCODER_USER_AGENT', '   ')
    assert user_agent() == DEFAULT_USER_AGENT                 # blank falls back, never sends an empty UA


def test_request_carries_the_configured_user_agent(monkeypatch):
    import family_tree.places as places
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'[]'

    def fake_urlopen(req, timeout=None):
        sent['ua'] = req.get_header('User-agent')
        sent['url'] = req.full_url
        return Resp()

    monkeypatch.setattr(places.urllib.request, 'urlopen', fake_urlopen)
    monkeypatch.setenv('GEOCODER_USER_AGENT', 'my-tree/2.0 (me@example.com)')
    places._nominatim_fetch('Leeds, UK')
    assert sent['ua'] == 'my-tree/2.0 (me@example.com)'
    assert 'Leeds' in sent['url'] and '@' not in sent['url']     # contact goes in the header, not the query


def test_cli_user_agent_flag_and_notice(monkeypatch, tmp_path, capsys):
    from family_tree import cli
    ged = tmp_path / 't.ged'
    ged.write_text('0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 BIRT\n2 PLAC Leeds, England\n0 TRLR\n', encoding='utf-8')
    monkeypatch.setenv('PLACES_FILE', str(tmp_path / 'p.json'))
    monkeypatch.delenv('GEOCODER_USER_AGENT', raising=False)
    import family_tree.places as places
    monkeypatch.setattr(places, '_nominatim_fetch', lambda q: [])      # never touch the network
    monkeypatch.setattr(places.time, 'sleep', lambda s: None)
    assert cli.main(['places', str(ged), '--geocode']) == 0
    out = capsys.readouterr().out
    assert 'identify themselves' in out and 'GEOCODER_USER_AGENT' in out
