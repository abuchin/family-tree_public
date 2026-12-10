"""End-to-end checks in a real browser, against the bundled sample family.

These cover what unit tests cannot see: that panes actually render with a size,
that Cytoscape hover highlights and clears, and that tabs and buttons work.
They start the app themselves on a free port and skip automatically when
Playwright or a browser is not installed:

    pip install -e ".[dev,browser]"
    playwright install chromium          # or just have Google Chrome installed
    pytest tests/browser

Opt out with ``pytest -m "not browser"``.
"""
import pytest

from tests.browser.helpers import (CY, empty_spot, hover_state, node_xy, on_screen,
                                   select_person, tab)

pytestmark = pytest.mark.browser
pytest.importorskip('playwright.sync_api')


# ── page health ──────────────────────────────────────────────────────────

def test_page_loads_cleanly_with_all_people(page):
    assert page.evaluate(f"{CY}.nodes().filter(n => !n.hasClass('fam-node')).length") == 25
    assert 'Invalid prop' not in page.inner_text('body')
    assert page.errors == [] and page.console_errors == []
    # every edge has real endpoints: Cytoscape cannot draw (and warns about) the rest
    assert page.evaluate(f"{CY}.edges().filter(e => e.source().empty() || e.target().empty()).length") == 0


# ── hover ────────────────────────────────────────────────────────────────

def test_hover_highlights_the_family_and_clears_on_mouse_out(page):
    x, y = node_xy(page, 'Morris Kowal')
    ex, ey = empty_spot(page)
    page.mouse.move(ex, ey)
    page.mouse.move(x, y, steps=6)
    page.wait_for_timeout(250)
    s = hover_state(page)
    assert s['hovered'] == ['Morris Kowal'] and s['dimmed'] > 0 and s['related'] >= 5
    page.mouse.move(ex, ey, steps=8)
    page.wait_for_timeout(400)
    assert hover_state(page) == {'hovered': [], 'dimmed': 0, 'related': 0}


def test_dropped_mouse_out_does_not_leave_a_stuck_highlight(page):
    """Cytoscape throttles mouse events and can drop the final mouse-out.

    When two mouse moves arrive in the same frame (the first over a person, the
    second out in empty space) only the first is processed, so the person would
    stay highlighted until the next movement.  Real input is too slow to trigger
    this reliably, so the two events are dispatched in one tick.
    """
    bx, by = node_xy(page, 'Kathleen Doyle')
    far_x, far_y = empty_spot(page)
    for _ in range(3):
        page.mouse.move(far_x, far_y)
        page.mouse.move(bx, by, steps=3)
        page.wait_for_timeout(300)
        assert hover_state(page)['hovered'] == ['Kathleen Doyle']
        page.evaluate("""([x1, y1, x2, y2]) => { const el = document.getElementById('family-graph');
            for (const [x, y] of [[x1, y1], [x2, y2]])
              el.dispatchEvent(new MouseEvent('mousemove', {clientX: x, clientY: y, bubbles: true})); }""",
                      [bx + 3, by + 3, far_x, far_y])
        page.wait_for_timeout(600)                   # then no further mouse movement
        assert hover_state(page)['dimmed'] == 0, hover_state(page)


# ── tabs render real content ─────────────────────────────────────────────

def test_tabs_are_not_blank_and_follow_the_selected_person(page):
    select_person(page, 'Jakub Kowal')
    assert 'Jakub Kowal' in page.locator('#info-panel').inner_text()

    assert on_screen(page, 'pane-tree')

    tab(page, 'Timeline')
    assert on_screen(page, 'pane-timeline') and not on_screen(page, 'pane-tree')
    box = page.locator('#pane-timeline').bounding_box()
    assert box['width'] > 600 and box['height'] > 300
    assert page.locator('#timeline-graph .scatterlayer .point').count() >= 3

    tab(page, 'Map')
    assert on_screen(page, 'pane-map') and not on_screen(page, 'pane-timeline')
    assert page.locator('#map-graph canvas').first.is_visible()

    tab(page, 'Tree')
    assert on_screen(page, 'pane-tree') and not on_screen(page, 'pane-map')
    assert page.errors == []


def test_panel_buttons_switch_views_and_keep_the_selection(page):
    select_person(page, 'Rivka Berg')
    page.locator('#open-timeline-btn').click()
    page.wait_for_timeout(800)
    assert page.locator('#view-tabs .active').inner_text() == 'Timeline'
    page.locator('#open-map-btn').click()
    page.wait_for_timeout(800)
    assert page.locator('#view-tabs .active').inner_text() == 'Map'
    assert 'Rivka Berg' in page.locator('#info-panel').inner_text()


# ── whole-family migration ───────────────────────────────────────────────

def test_family_migration_button_toggles_both_views(page):
    btn = page.locator('#family-mode-btn')
    assert not btn.is_visible()                                   # hidden on the Tree tab
    tab(page, 'Timeline')
    assert btn.is_visible() and btn.inner_text() == 'Show all family migration'

    btn.click()
    page.wait_for_timeout(1500)
    assert btn.inner_text() == 'Back to selected person'
    rows = page.evaluate("""() => { const t = document.querySelector('#timeline-graph .ytick');
        return document.querySelectorAll('#timeline-graph .ytick text').length; }""")
    assert rows >= 15                                             # most of the sample family moved

    tab(page, 'Map')                                              # mode carries over to the map
    assert btn.is_visible() and btn.inner_text() == 'Back to selected person'
    page.wait_for_timeout(1500)
    note = page.locator('#map-graph .annotation-text').first.text_content()
    assert 'routes' in note and 'people' in note

    btn.click()
    page.wait_for_timeout(1200)
    assert btn.inner_text() == 'Show all family migration'
    assert page.errors == [] and page.console_errors == []


def test_clicking_a_timeline_event_in_family_mode_opens_that_person(page):
    tab(page, 'Timeline')
    page.locator('#family-mode-btn').click()
    page.wait_for_timeout(1500)
    assert 'Click a person' in page.locator('#info-panel').inner_text()
    page.locator('#timeline-graph .scatterlayer .point').nth(5).click(force=True)
    page.wait_for_timeout(1000)
    assert 'Click a person' not in page.locator('#info-panel').inner_text()


def test_picking_a_person_in_the_tree_leaves_family_mode(page):
    tab(page, 'Timeline')
    page.locator('#family-mode-btn').click()
    page.wait_for_timeout(1200)
    tab(page, 'Tree')
    select_person(page, 'Mia Kowal')
    tab(page, 'Timeline')
    assert page.locator('#family-mode-btn').inner_text() == 'Show all family migration'


@pytest.mark.parametrize('steps', [6, 1])           # a gradual move, and a single jump (flick / click())
def test_leaving_the_graph_for_the_sidebar_clears_the_highlight(page, steps):
    """Hovering a person and then heading for a sidebar button must not leave the tree dimmed."""
    x, y = node_xy(page, 'Morris Kowal')
    page.mouse.move(*empty_spot(page))
    page.mouse.move(x, y, steps=5)
    page.wait_for_timeout(250)
    assert hover_state(page)['dimmed'] > 0
    side = page.locator('#reset-btn').bounding_box()               # a control outside the graph
    page.mouse.move(side['x'] + 20, side['y'] + 10, steps=steps)
    page.wait_for_timeout(500)
    assert hover_state(page) == {'hovered': [], 'dimmed': 0, 'related': 0}
