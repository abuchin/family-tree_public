"""Tests of the pure selection reducer (no Dash involved)."""
import pytest

from family_tree.config import PERSON_COLORS
from family_tree.gedcom_parser import parse_gedcom
from family_tree.relations import Relations
from family_tree.selection import (EMPTY_SELECTION, MAX_BRANCHES, colors_for, fresh, normalise,
                           reduce)
from tests.conftest import SAMPLE_GED


@pytest.fixture(scope='module')
def ctx():
    inds, fams = parse_gedcom(SAMPLE_GED)
    by_name = {i.full_name: i.id for i in inds.values()}
    names = {i.id: i.full_name for i in inds.values()}
    return Relations(inds, fams), names, by_name


def act(ctx, sel, **action):
    rel, names, _ = ctx
    return reduce(sel, action, rel, names)


def test_selecting_a_person_resets_modes_but_keeps_the_year_range(ctx):
    _, _, ids = ctx
    j = ids['Jakub Kowal']
    start = fresh(family_mode=True, filter_place='P', years=[1900, 1950])
    new = act(ctx, start, type='select', pid=j)
    assert new == fresh(people=[j], focus=j, years=[1900, 1950])


def test_selecting_a_person_keeps_branches_so_a_second_one_can_be_started(ctx):
    _, _, ids = ctx
    j, t = ids['Jakub Kowal'], ids['Thomas Doyle']
    one = act(ctx, fresh(people=[j], focus=j), type='branch_new', relation='descendants')
    moved = act(ctx, one, type='select', pid=t)
    assert moved['branches'] == one['branches'] and moved['focus'] == t and moved['people'] == [t]
    two = act(ctx, moved, type='branch_new', relation='descendants')
    assert [b['label'] for b in two['branches']] == ["Jakub Kowal's descendants", "Thomas Doyle's descendants"]
    # the two lines intermarry (Morris Kowal + Kathleen Doyle), so their branches overlap; the
    # shared people keep the first branch's colour
    shared = set(two['branches'][0]['people']) & set(two['branches'][1]['people'])
    assert shared and all(colors_for(two)[p] == colors_for(two)[two['branches'][0]['people'][0]] for p in shared)


@pytest.mark.parametrize('relation,expected', [
    ('parents', {'Jakub Kowal', 'Rivka Berg'}),
    ('siblings', {'Samuel Kowal', 'Esther Kowal'}),
    ('children', {'Daniel Kowal', 'Ruth Kowal'}),
])
def test_add_relatives_keeps_the_focus_and_appends(ctx, relation, expected):
    _, names, ids = ctx
    m = ids['Morris Kowal'] if relation != 'children' else ids['Morris Kowal']
    sel = fresh(people=[m], focus=m)
    new = act(ctx, sel, type='add', relation=relation)
    got = {names[p] for p in new['people']} - {'Morris Kowal'}
    assert new['people'][0] == m and got == expected
    assert new['focus'] == m


def test_adding_twice_does_not_duplicate(ctx):
    _, _, ids = ctx
    m = ids['Morris Kowal']
    once = act(ctx, fresh(people=[m], focus=m), type='add', relation='siblings')
    twice = act(ctx, once, type='add', relation='siblings')
    assert twice['people'] == once['people'] and len(set(twice['people'])) == len(twice['people'])


def test_add_leaves_family_and_compare_modes(ctx):
    _, _, ids = ctx
    m = ids['Morris Kowal']
    sel = fresh(people=[m], focus=m, family_mode=True,
                branches=[{'id': 'b1', 'label': 'x', 'people': [m]}])
    new = act(ctx, sel, type='add', relation='parents')
    assert new['family_mode'] is False and new['branches'] == []


def test_add_needs_a_focused_person_and_a_known_relation(ctx):
    _, _, ids = ctx
    assert act(ctx, fresh(), type='add', relation='parents') is None
    m = ids['Morris Kowal']
    assert act(ctx, fresh(people=[m], focus=m), type='add', relation='cousins') is None


def test_selection_is_capped_with_a_note(ctx, monkeypatch):
    import family_tree.selection as s
    monkeypatch.setattr(s, 'MAX_PEOPLE', 5)
    _, _, ids = ctx
    j = ids['Jakub Kowal']
    new = act(ctx, fresh(people=[j], focus=j), type='add', relation='descendants')
    assert len(new['people']) == 5 and j in new['people'] and 'first 5 of' in new['note']


def test_only_and_remove(ctx):
    _, _, ids = ctx
    m, e = ids['Morris Kowal'], ids['Esther Kowal']
    sel = fresh(people=[m, e], focus=m)
    assert act(ctx, sel, type='only')['people'] == [m]
    gone = act(ctx, sel, type='remove', pid=m)
    assert gone['people'] == [e] and gone['focus'] == e            # focus moves on
    assert act(ctx, sel, type='remove', pid='@NOPE@') is None
    assert act(ctx, fresh(people=[m], focus=m), type='remove', pid=m)['focus'] is None


def test_focus_only_within_the_selection(ctx):
    _, _, ids = ctx
    m, e = ids['Morris Kowal'], ids['Esther Kowal']
    assert act(ctx, fresh(people=[m, e], focus=m), type='focus', pid=e)['focus'] == e
    assert act(ctx, fresh(people=[m], focus=m), type='focus', pid=e) is None


def test_branch_new_builds_a_labelled_group_including_the_focus(ctx):
    _, names, ids = ctx
    j = ids['Jakub Kowal']
    new = act(ctx, fresh(people=[j], focus=j), type='branch_new', relation='descendants')
    (b,) = new['branches']
    assert b['label'] == "Jakub Kowal's descendants" and b['id'] == 'b1'
    assert b['people'][0] == j and 'Mia Kowal' in {names[p] for p in b['people']}
    assert new['family_mode'] is False


def test_branches_get_unique_ids_and_labels_and_are_capped(ctx):
    _, _, ids = ctx
    j = ids['Jakub Kowal']
    sel = fresh(people=[j], focus=j)
    for _ in range(3):
        sel = act(ctx, sel, type='branch_new', relation='descendants')
    assert [b['id'] for b in sel['branches']] == ['b1', 'b2', 'b3']
    assert len({b['label'] for b in sel['branches']}) == 3
    sel = act(ctx, sel, type='branch_remove', id='b2')
    sel = act(ctx, sel, type='branch_new', relation='ancestors')
    assert [b['id'] for b in sel['branches']] == ['b1', 'b3', 'b2']        # freed id is reused
    while len(sel['branches']) < MAX_BRANCHES:
        sel = act(ctx, sel, type='branch_new', relation='descendants')
    over = act(ctx, sel, type='branch_new', relation='descendants')
    assert len(over['branches']) == MAX_BRANCHES and 'At most' in over['note']


def test_branch_remove_clear_and_noops(ctx):
    _, _, ids = ctx
    j = ids['Jakub Kowal']
    sel = act(ctx, fresh(people=[j], focus=j), type='branch_new', relation='descendants')
    assert act(ctx, sel, type='branch_remove', id='zzz') is None
    assert act(ctx, sel, type='branches_clear')['branches'] == []
    assert act(ctx, fresh(), type='branches_clear') is None


def test_family_toggle_and_branches_are_mutually_exclusive(ctx):
    _, _, ids = ctx
    j = ids['Jakub Kowal']
    withb = act(ctx, fresh(people=[j], focus=j), type='branch_new', relation='descendants')
    fam = act(ctx, withb, type='family_toggle')
    assert fam['family_mode'] is True and fam['branches'] == []
    assert act(ctx, fam, type='family_toggle')['family_mode'] is False
    again = act(ctx, fam, type='branch_new', relation='descendants')
    assert again['family_mode'] is False and len(again['branches']) == 1


def test_year_range_set_and_cleared_and_survives_reset_of_filters(ctx):
    sel = act(ctx, fresh(), type='years', years=[1900, 1950])
    assert sel['years'] == [1900, 1950]
    assert act(ctx, sel, type='years', years=None)['years'] is None
    assert act(ctx, sel, type='clear_filter')['years'] == [1900, 1950]
    assert act(ctx, sel, type='reset')['years'] is None


def test_place_actions_match_the_previous_behaviour(ctx):
    sel = fresh(highlight_place='x')
    on = act(ctx, sel, type='map_click', place='P')
    assert on['filter_place'] == 'P' and on['highlight_place'] is None
    assert act(ctx, on, type='map_click', place='P')['filter_place'] is None
    assert act(ctx, sel, type='map_click', place=None) is None
    assert act(ctx, sel, type='timeline_click', pid=None) is None
    tl = act(ctx, fresh(people=['@A@'], focus='@A@'), type='timeline_click', pid='@B@', place='Q')
    assert tl['focus'] == '@B@' and tl['highlight_place'] == 'Q' and tl['people'] == ['@A@']


def test_normalise_tolerates_an_old_stored_selection():
    old = {'people': ['@A@'], 'focus': '@A@', 'filter_place': None,
           'highlight_place': None, 'family_mode': False}               # no branches/years/note
    new = normalise(old)
    assert new['branches'] == [] and new['years'] is None and new['note'] == ''
    assert set(new) == set(EMPTY_SELECTION)


def test_colours_follow_the_selection_or_the_branches():
    assert colors_for(fresh(people=['@A@', '@B@'])) == {'@A@': PERSON_COLORS[0], '@B@': PERSON_COLORS[1]}
    cmp = fresh(branches=[{'id': 'b1', 'label': 'x', 'people': ['@A@', '@B@']},
                          {'id': 'b2', 'label': 'y', 'people': ['@B@', '@C@']}])
    assert colors_for(cmp) == {'@A@': PERSON_COLORS[0], '@B@': PERSON_COLORS[0], '@C@': PERSON_COLORS[1]}


def test_fresh_does_not_share_lists_between_calls():
    a, b = fresh(), fresh()
    a['people'].append('@X@')
    assert b['people'] == [] and EMPTY_SELECTION['people'] == []
