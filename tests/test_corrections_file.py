"""Data corrections loaded from a JSON file (instead of being edited into the source)."""
import json

import pytest

from family_tree.corrections import Corrections, apply, load_corrections, parse_corrections
from family_tree.data import load_family
from family_tree.gedcom_parser import Family, Individual
from tests.conftest import SAMPLE_GED

VALID = {
    'individuals': {
        '@I1@': {'birth_year': 1875, 'birth_date': 'ABT 1875', 'reason': 'placeholder'},
        '@I2@': {'birth_year': None, 'birth_date': '', 'reason': 'copy-paste'},
        '@I3@': {'birth_year': 1900},                                  # reason and date are optional
    },
    'remove_children': {'@F1@': ['@I9@', '@I8@']},
}


def test_parse_valid_corrections():
    c = parse_corrections(VALID)
    assert c.individuals['@I1@'] == (1875, 'ABT 1875', 'placeholder')
    assert c.individuals['@I2@'] == (None, '', 'copy-paste')
    assert c.individuals['@I3@'] == (1900, '', '')
    assert c.remove_children == {'@F1@': {'@I9@', '@I8@'}}
    assert bool(c) and not bool(Corrections())


@pytest.mark.parametrize('raw,message', [
    ([], 'expected a JSON object'),
    ({'typo': {}}, "unknown key(s) ['typo']"),
    ({'individuals': {'@I1@': 'x'}}, "individuals['@I1@'] must be an object"),
    ({'individuals': {'@I1@': {'birth_year': '1875'}}}, 'birth_year must be a whole number or null'),
    ({'individuals': {'@I1@': {'birth_year': True}}}, 'birth_year must be a whole number or null'),
    ({'remove_children': {'@F1@': '@I2@'}}, "remove_children['@F1@'] must be a list of person ids"),
    ({'remove_children': {'@F1@': [1]}}, 'must be a list of person ids'),
])
def test_malformed_corrections_explain_what_is_wrong(raw, message):
    with pytest.raises(ValueError) as exc:
        parse_corrections(raw, source='fix.json')
    assert message in str(exc.value) and 'fix.json' in str(exc.value)


def test_load_from_file_and_errors(tmp_path):
    good = tmp_path / 'c.json'
    good.write_text(json.dumps(VALID), encoding='utf-8')
    assert load_corrections(str(good)).individuals['@I1@'][0] == 1875
    with pytest.raises(FileNotFoundError, match='Corrections file not found'):
        load_corrections(str(tmp_path / 'nope.json'))
    bad = tmp_path / 'bad.json'
    bad.write_text('{not json', encoding='utf-8')
    with pytest.raises(ValueError, match='not valid JSON'):
        load_corrections(str(bad))


def test_apply_with_nothing_is_a_noop():
    inds = {'@I1@': Individual(id='@I1@', full_name='A', birth_year=1900)}
    assert apply(inds, {}, None)[2] == [] and apply(inds, {}, Corrections())[2] == []
    assert inds['@I1@'].birth_year == 1900


def test_apply_unlinks_children_and_logs_every_change_and_problem():
    inds = {i: Individual(id=i, full_name=i.strip('@'), famc=['@F1@'] if i == '@C@' else [])
            for i in ('@H@', '@W@', '@C@', '@D@')}
    fams = {'@F1@': Family(id='@F1@', husband_id='@H@', wife_id='@W@', child_ids=['@C@', '@D@'])}
    fix = Corrections(individuals={'@NOPE@': (1900, '1900', 'x')},
                      remove_children={'@F1@': {'@C@', '@Z@'}, '@F404@': {'@C@'}})
    _, fams, log = apply(inds, fams, fix)
    assert fams['@F1@'].child_ids == ['@D@'] and inds['@C@'].famc == []
    text = '\n'.join(log)
    assert 'UNLINKED C (@C@) from family @F1@ (husband: H, wife: W)' in text
    assert 'WARNING: @NOPE@ not found' in text
    assert 'WARNING: @Z@ is not a child of @F1@' in text
    assert 'WARNING: family @F404@ not found' in text


def test_corrections_fix_the_sample_dataset_end_to_end(tmp_path):
    before = load_family(SAMPLE_GED)
    assert {i.name for i in before.issues} == {'Samuel Kowal', 'Helen Price'}
    path = tmp_path / 'fix.json'
    ids = {i.full_name: i.id for i in before.individuals.values()}
    path.write_text(json.dumps({'individuals': {
        # Clearing a doubtful year removes the age checks that depend on it (moving Samuel to
        # 1895 would instead make him impossibly old for his mother's age, a new issue).
        ids['Samuel Kowal']: {'birth_year': None, 'birth_date': '', 'reason': 'demo'},
        ids['Helen Price']:  {'birth_year': None, 'birth_date': '', 'reason': 'demo'},
    }}), encoding='utf-8')
    after = load_family(SAMPLE_GED, load_corrections(str(path)))
    assert after.issues == [] and len(after.corrections_log) == 2
    # the cleared date shows on the Timeline's birth event too (its place is kept)
    births = [e for e in after.person_events[ids['Samuel Kowal']] if e['type'] == 'BIRT']
    assert births[0]['date_raw'] == '' and births[0]['year'] is None and births[0]['place']
