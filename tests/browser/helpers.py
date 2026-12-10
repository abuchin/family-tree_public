"""Helpers shared by the browser tests."""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SAMPLE_GED = os.path.join(ROOT, 'family_tree', 'sample', 'sample_family.ged')
SAMPLE_PLACES = os.path.join(ROOT, 'family_tree', 'sample', 'sample_places.json')
SAMPLE_NAMES = os.path.join(ROOT, 'family_tree', 'sample', 'sample_names_ru.json')
CY = "document.getElementById('family-graph')._cyreg.cy"


def tab(page, name):
    page.locator('#view-tabs').get_by_text(name, exact=True).click()
    page.wait_for_timeout(600)


def node_xy(page, name):
    """Page coordinates of a person's node."""
    pos = page.evaluate("""(name) => { const n = %s.nodes().filter(x => x.data('full_name') === name)[0];
        return n ? n.renderedPosition() : null; }""" % CY, name)
    assert pos, f'{name} not in graph'
    box = page.locator('#family-graph').bounding_box()
    return box['x'] + pos['x'], box['y'] + pos['y']


def hover_state(page):
    return page.evaluate("""() => { const cy = %s;
        return {hovered: cy.elements('.hovered').map(e => e.data('full_name')),
                dimmed: cy.elements('.dimmed').length, related: cy.elements('.related').length}; }""" % CY)


def empty_spot(page):
    pt = page.evaluate("""() => { const cy = %s, w = cy.width(), h = cy.height();
        for (let X = 20; X < w; X += 30) for (let Y = 20; Y < h; Y += 30) {
          if (!cy.nodes().some(n => { const r = n.renderedBoundingBox({includeLabels: false});
                return X >= r.x1 - 8 && X <= r.x2 + 8 && Y >= r.y1 - 8 && Y <= r.y2 + 8; })) return {x: X, y: Y}; }
        return null; }""" % CY)
    box = page.locator('#family-graph').bounding_box()
    return box['x'] + pt['x'], box['y'] + pt['y']




def on_screen(page, pane):
    """True when *pane* is the element actually painted in the middle of the main area.

    Counting DOM nodes or measuring a box is not enough: with its positioning lost a
    pane still has a size but sits below the fold, so the user sees a blank tab.
    """
    return page.evaluate("""(sel) => { const el = document.elementFromPoint(1000, 450);
        return !!el && !!el.closest(sel); }""", f'#{pane}')


def select_person(page, name):
    x, y = node_xy(page, name)
    page.mouse.click(x, y)
    page.wait_for_timeout(900)
