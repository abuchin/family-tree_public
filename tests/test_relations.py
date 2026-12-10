"""Tests for family relationships, on the bundled sample family and on edge cases."""
import pytest

from family_tree.gedcom_parser import Family, Individual, parse_gedcom
from family_tree.relations import Relations
from tests.conftest import SAMPLE_GED


@pytest.fixture(scope='module')
def rel():
    inds, fams = parse_gedcom(SAMPLE_GED)
    by_name = {i.full_name: i.id for i in inds.values()}
    r = Relations(inds, fams)
    r.id = lambda n: by_name[n]
    r.names = lambda ids: [inds[i].full_name for i in ids]
    return r


def test_parents_and_children(rel):
    assert rel.names(rel.parents(rel.id('Morris Kowal'))) == ['Jakub Kowal', 'Rivka Berg']
    assert rel.names(rel.children(rel.id('Jakub Kowal'))) == ['Samuel Kowal', 'Esther Kowal', 'Morris Kowal']


def test_siblings_exclude_the_person(rel):
    sibs = rel.names(rel.siblings(rel.id('Morris Kowal')))
    assert sibs == ['Samuel Kowal', 'Esther Kowal'] and 'Morris Kowal' not in sibs


def test_partners(rel):
    assert rel.names(rel.partners(rel.id('Morris Kowal'))) == ['Kathleen Doyle']


def test_descendants_cover_every_generation(rel):
    d = rel.names(rel.descendants(rel.id('Jakub Kowal')))
    assert 'Morris Kowal' in d and 'Daniel Kowal' in d and 'Mia Kowal' in d and 'Jakub Kowal' not in d
    assert rel.descendants(rel.id('Mia Kowal')) == []


def test_ancestors_cover_every_generation(rel):
    a = rel.names(rel.ancestors(rel.id('Mia Kowal')))
    assert 'Daniel Kowal' in a and 'Morris Kowal' in a and 'Jakub Kowal' in a and 'Thomas Doyle' in a


def test_results_are_ordered_by_birth_year(rel):
    years = [rel.individuals[p].birth_year for p in rel.descendants(rel.id('Jakub Kowal'))]
    assert years == sorted(years)


def test_limit_caps_the_result(rel):
    assert len(rel.descendants(rel.id('Jakub Kowal'), limit=3)) == 3


def _mini():
    a, b, c, d = (Individual(id=i, full_name=n, birth_year=y) for i, n, y in
                  [('@A@', 'A', 1900), ('@B@', 'B', 1901), ('@C@', 'C', 1930), ('@D@', 'D', None)])
    inds = {i.id: i for i in (a, b, c, d)}
    fams = {'@F1@': Family(id='@F1@', husband_id='@A@', wife_id='@B@', child_ids=['@C@', '@GHOST@', '@C@']),
            '@F2@': Family(id='@F2@', husband_id='@A@', wife_id='@MISSING@', child_ids=['@D@'])}
    a.fams, b.fams = ['@F1@', '@F2@'], ['@F1@']
    c.famc, d.famc = ['@F1@'], ['@F2@']
    return Relations(inds, fams)


def test_half_siblings_are_included_by_default_and_optional():
    r = _mini()
    assert r.siblings('@C@') == ['@D@']                       # shares parent A only
    assert r.siblings('@C@', half=False) == []


def test_missing_people_and_duplicates_are_ignored():
    r = _mini()
    assert r.children('@A@') == ['@C@', '@D@']                # no @GHOST@, @C@ once
    assert r.parents('@D@') == ['@A@']                        # @MISSING@ dropped
    assert r.parents('@NOBODY@') == [] and r.descendants('@NOBODY@') == []


def test_cycles_do_not_loop_forever():
    inds = {i: Individual(id=i, full_name=i) for i in ('@X@', '@Y@')}
    fams = {'@F1@': Family(id='@F1@', husband_id='@X@', child_ids=['@Y@']),
            '@F2@': Family(id='@F2@', husband_id='@Y@', child_ids=['@X@'])}
    inds['@X@'].fams, inds['@Y@'].fams = ['@F1@'], ['@F2@']
    inds['@X@'].famc, inds['@Y@'].famc = ['@F2@'], ['@F1@']
    r = Relations(inds, fams)
    assert r.descendants('@X@') == ['@Y@'] and r.ancestors('@X@') == ['@Y@']
