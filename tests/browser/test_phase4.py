"""Phase 4 in a real browser: growing the selection, colours, year range, compare branches."""
import re

import pytest

from family_tree.config import PERSON_COLORS
from tests.browser.helpers import CY, select_person, tab

pytestmark = pytest.mark.browser
pytest.importorskip('playwright.sync_api')


def rgb(hex_colour):
    h = hex_colour.lstrip('#')
    return 'rgb({},{},{})'.format(*(int(h[i:i + 2], 16) for i in (0, 2, 4)))


def node_style(page, name, prop):
    return page.evaluate("""([name, prop]) => { const n = %s.nodes().filter(x => x.data('full_name') === name)[0];
        return n ? n.style(prop) : null; }""" % CY, [name, prop])


def panel(page):
    return page.locator('#selection-list').inner_text()


def timeline_rows(page):
    page.wait_for_timeout(600)
    return page.evaluate("""() => Array.from(document.querySelectorAll('#timeline-graph .ytick text'))
                                        .map(t => t.textContent)""")


def legend_names(page, graph):
    page.wait_for_timeout(600)
    return page.evaluate("""(g) => Array.from(document.querySelectorAll('#' + g + ' .legendtext'))
                                        .map(t => t.textContent)""", graph)


# ── growing the selection ────────────────────────────────────────────────

def test_add_siblings_builds_a_selection_list_with_colours_everywhere(page):
    select_person(page, 'Morris Kowal')
    assert 'Selected' not in panel(page)                          # one person needs no list
    page.locator('#add-siblings-btn').click()
    page.wait_for_timeout(900)
    text = panel(page)
    assert 'Selected (3)' in text
    for name in ('Morris Kowal', 'Samuel Kowal', 'Esther Kowal'):
        assert name in text

    # the Tree rings each selected person in the colour used by the Timeline and Map
    for name, colour in zip(('Morris Kowal', 'Samuel Kowal', 'Esther Kowal'), PERSON_COLORS, strict=False):
        assert node_style(page, name, 'border-color') == rgb(colour), name
        assert node_style(page, name, 'border-width') == '6px'
    assert node_style(page, 'Jakub Kowal', 'border-width') != '6px'      # unselected stay plain

    tab(page, 'Timeline')
    assert len(timeline_rows(page)) == 3


def test_selection_list_removes_and_resets(page):
    select_person(page, 'Morris Kowal')
    page.locator('#add-siblings-btn').click()
    page.wait_for_timeout(900)
    page.locator('[id*="remove-person"]').nth(2).click()           # drop Esther
    page.wait_for_timeout(700)
    assert 'Selected (2)' in panel(page) and 'Esther' not in panel(page)
    assert node_style(page, 'Esther Kowal', 'border-width') != '6px'    # her ring is removed too
    page.locator('#only-person-btn').click()
    page.wait_for_timeout(700)
    assert 'Selected' not in panel(page)


def test_add_parents_and_descendants(page):
    select_person(page, 'Morris Kowal')
    page.locator('#add-parents-btn').click()
    page.wait_for_timeout(700)
    assert 'Selected (3)' in panel(page) and 'Rivka Berg' in panel(page)
    page.locator('#add-descendants-btn').click()
    page.wait_for_timeout(700)
    assert 'Daniel Kowal' in panel(page) and 'Mia Kowal' in panel(page)


def test_tree_colours_survive_a_search_highlight(page):
    select_person(page, 'Morris Kowal')
    page.locator('#add-siblings-btn').click()
    page.wait_for_timeout(700)
    page.fill('#search-input', 'Mia')
    page.keyboard.press('Enter')
    page.wait_for_timeout(1200)                                    # search swaps the whole stylesheet
    assert node_style(page, 'Morris Kowal', 'border-color') == rgb(PERSON_COLORS[0])
    assert node_style(page, 'Morris Kowal', 'border-width') == '6px'


# ── year range ───────────────────────────────────────────────────────────

def set_range(page, lo_frac, hi_frac):
    """A click on the rail moves the *nearest* handle, so set the upper one first and
    then a lower position that is closer to the lower handle than to the upper one."""
    assert lo_frac < hi_frac / 2
    rail = page.locator('#year-slider .rc-slider-rail').bounding_box()
    y = rail['y'] + rail['height'] / 2
    page.mouse.click(rail['x'] + rail['width'] * hi_frac, y)
    page.wait_for_timeout(500)
    page.mouse.click(rail['x'] + rail['width'] * lo_frac, y)
    page.wait_for_timeout(1200)


def x_range(page):
    return page.evaluate("""() => document.querySelector('#timeline-graph .js-plotly-plot')._fullLayout.xaxis.range""")


def test_year_slider_limits_timeline_and_map_and_reset_restores_it(page):
    select_person(page, 'Jakub Kowal')
    page.locator('#open-timeline-btn').click()
    page.wait_for_timeout(800)
    assert page.locator('#year-controls').is_visible()
    assert '(all)' in page.locator('#year-label').inner_text()

    set_range(page, 0.30, 0.62)                                    # a window in the middle of the data
    label = page.locator('#year-label').inner_text()
    lo, hi = (int(v) for v in re.findall(r'\d{4}', label))
    assert '(all)' not in label and 1800 < lo < hi < 2025
    rng = x_range(page)
    assert abs(rng[0] - lo) < 0.5 and abs(rng[1] - (hi + 1)) < 0.5     # axis follows the slider
    assert 'undated events are hidden' in page.locator('#timeline-graph').inner_text()

    tab(page, 'Map')
    page.wait_for_timeout(1200)
    assert page.locator('#map-graph canvas').first.is_visible()

    page.locator('#reset-btn').click()                              # Reset View also resets the years
    page.wait_for_timeout(1200)
    assert '(all)' in page.locator('#year-label').inner_text()


def test_year_controls_are_hidden_on_the_tree_tab(page):
    assert not page.locator('#year-controls').is_visible()
    tab(page, 'Timeline')
    assert page.locator('#year-controls').is_visible()
    tab(page, 'Tree')
    assert not page.locator('#year-controls').is_visible()


# ── compare branches ─────────────────────────────────────────────────────

def test_compare_two_branches_end_to_end(page):
    select_person(page, 'Jakub Kowal')
    page.locator('#branch-desc-btn').click()
    page.wait_for_timeout(900)
    assert page.locator('#branch-bar').is_visible()
    assert "Jakub Kowal's descendants" in page.locator('#branch-list').inner_text()

    select_person(page, 'Thomas Doyle')                              # picking someone keeps the branch
    assert page.locator('#branch-bar').is_visible()
    page.locator('#branch-desc-btn').click()
    page.wait_for_timeout(900)
    names = page.locator('#branch-list').inner_text()
    assert "Jakub Kowal's descendants" in names and "Thomas Doyle's descendants" in names

    # both views compare the branches, each with a two-entry legend in the branch colours
    tab(page, 'Timeline')
    assert len(timeline_rows(page)) > 15
    assert set(legend_names(page, 'timeline-graph')) == {"Jakub Kowal's descendants", "Thomas Doyle's descendants"}
    tab(page, 'Map')
    page.wait_for_timeout(1200)
    assert set(legend_names(page, 'map-graph')) == {"Jakub Kowal's descendants", "Thomas Doyle's descendants"}

    # remove one branch, then clear the rest: back to a single person
    page.locator('[id*="remove-branch"]').first.click()
    page.wait_for_timeout(900)
    assert "Jakub Kowal's descendants" not in page.locator('#branch-list').inner_text()
    page.locator('#clear-branches-btn').click()
    page.wait_for_timeout(900)
    assert not page.locator('#branch-bar').is_visible()
    assert page.errors == [] and page.console_errors == []


def test_family_mode_and_branches_do_not_mix(page):
    select_person(page, 'Jakub Kowal')
    page.locator('#branch-desc-btn').click()
    page.wait_for_timeout(700)
    tab(page, 'Timeline')
    page.locator('#family-mode-btn').click()
    page.wait_for_timeout(1000)
    assert not page.locator('#branch-bar').is_visible()             # family mode replaced the branches
