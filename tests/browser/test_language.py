"""The EN | RU button in a real browser.

The Python tests check the wording; these check what only a browser can: that the Cytoscape
labels are swapped in place (so pan, zoom and selection survive), that the tab labels update,
that the choice is remembered, and that nothing logs an error while switching.
"""
import pytest

from tests.browser.helpers import CY, node_xy, select_person, tab

pytestmark = pytest.mark.browser
pytest.importorskip('playwright.sync_api')

JAKUB = "Jakub Kowal"


def node_label(page, full_name):
    return page.evaluate(f"""(n) => {CY}.nodes().filter(x => x.data('full_name') === n)[0].data('label')""",
                         full_name)


def use(page, code):
    """Click the EN or RU button and wait until the page has caught up."""
    page.click(f'#lang-{code}-btn')
    page.wait_for_function('(c) => document.documentElement.lang === c', arg=code, timeout=10000)
    page.wait_for_timeout(500)


def tab_labels(page):
    return page.locator('#view-tabs').inner_text().split()


def test_the_page_starts_in_english_with_both_buttons(page):
    assert page.locator('#lang-en-btn').inner_text() == 'EN' and page.locator('#lang-ru-btn').inner_text() == 'RU'
    assert tab_labels(page) == ['Tree', 'Timeline', 'Map']
    assert node_label(page, JAKUB) == 'Jakub\nKowal\n1880 – 1951'
    assert page.evaluate('document.documentElement.lang') == 'en'


def test_the_button_switches_the_interface_and_the_names_both_ways(page):
    use(page, 'ru')
    assert tab_labels(page) == ['Древо', 'Хронология', 'Карта']
    assert page.locator('#sidebar-title').inner_text() == 'Семейное древо'
    assert page.locator('#sidebar-counts').inner_text() == '25 человек · 8 семей'
    assert page.locator('#search-input').get_attribute('placeholder') == 'Поиск по имени…'
    assert page.locator('#reset-btn').inner_text() == 'Сбросить вид'
    assert page.title() == 'Семейное древо'
    assert node_label(page, JAKUB) == 'Якуб\nКовал\n1880 – 1951'
    assert 'active' in page.locator('#lang-ru-btn').get_attribute('class')

    use(page, 'en')
    assert tab_labels(page) == ['Tree', 'Timeline', 'Map']
    assert page.title() == 'Family Tree' and page.locator('#sidebar-counts').inner_text() == '25 people · 8 families'
    assert node_label(page, JAKUB) == 'Jakub\nKowal\n1880 – 1951'
    assert 'active' in page.locator('#lang-en-btn').get_attribute('class')
    assert page.errors == [] and page.console_errors == []


def test_every_person_changes_script_and_none_is_left_blank(page):
    use(page, 'ru')
    labels = page.evaluate(f"{CY}.nodes().filter(n => !n.hasClass('fam-node')).map(n => n.data('label'))")
    assert len(labels) == 25 and all(labels)
    assert all(any('Ѐ' <= ch <= 'ӿ' for ch in lab) for lab in labels)       # all Cyrillic
    assert not any('Kowal' in lab for lab in labels)


def test_the_choice_is_remembered_after_a_reload(page, server):
    use(page, 'ru')
    page.reload(wait_until='networkidle')
    page.wait_for_function(f"{CY} && {CY}.nodes().length > 0", timeout=30000)
    page.wait_for_function("document.documentElement.lang === 'ru'", timeout=10000)
    page.wait_for_timeout(500)
    assert tab_labels(page) == ['Древо', 'Хронология', 'Карта']
    assert node_label(page, 'Jakub Kowal').startswith('Якуб')


def test_switching_keeps_the_view_and_the_selection(page):
    select_person(page, JAKUB)
    page.evaluate(f"{CY}.zoom({{level: 1.2, renderedPosition: {{x: 400, y: 300}}}})")
    page.wait_for_timeout(300)
    before = page.evaluate(f"({{zoom: {CY}.zoom(), pan: {CY}.pan()}})")
    assert 'Jakub Kowal' in page.locator('#info-panel').inner_text()

    use(page, 'ru')
    after = page.evaluate(f"({{zoom: {CY}.zoom(), pan: {CY}.pan()}})")
    assert after == before                                                      # nothing was re-laid out
    panel = page.locator('#info-panel').inner_text()
    assert 'Якуб Ковал' in panel and 'Рождение:' in panel and 'ок. 1880' in panel
    assert page.locator('#add-descendants-btn').inner_text() == 'Все потомки'
    assert page.locator('#branch-desc-btn').inner_text() == '↓ потомки'

    use(page, 'en')
    assert 'Born:' in page.locator('#info-panel').inner_text()
    assert 'Jakub Kowal' in page.locator('#info-panel').inner_text()           # still the same person


def test_search_works_in_either_script(page):
    use(page, 'ru')
    box = page.locator('#search-input')
    box.fill('ковал')
    box.press('Enter')
    page.wait_for_selector('#search-results-panel div[id*="search-result"]', timeout=10000)
    results = page.locator('#search-results-panel').inner_text()
    assert 'Якуб Ковал' in results and 'Рут Ковал' in results and 'совпадений' in results
    box.fill('Jakub')
    box.press('Enter')
    page.wait_for_function("document.querySelector('#search-results-panel').innerText.includes('1 совпадение')",
                           timeout=10000)
    assert 'Якуб Ковал' in page.locator('#search-results-panel').inner_text()


def test_an_open_search_is_reworded_when_the_language_changes(page):
    box = page.locator('#search-input')
    box.fill('Jakub')
    box.press('Enter')
    page.wait_for_selector('#search-results-panel div[id*="search-result"]', timeout=10000)
    assert 'Jakub Kowal' in page.locator('#search-results-panel').inner_text()
    use(page, 'ru')
    page.wait_for_function("document.querySelector('#search-results-panel').innerText.includes('Якуб')",
                           timeout=10000)
    assert 'Jakub' not in page.locator('#search-results-panel').inner_text()


def test_timeline_and_map_follow_the_language(page):
    select_person(page, JAKUB)
    use(page, 'ru')
    tab(page, 'Хронология')
    page.wait_for_selector('#timeline-graph .xtitle', timeout=15000)
    assert page.locator('#timeline-graph .xtitle').text_content() == 'Год'
    assert 'Якуб Ковал' in page.locator('#timeline-graph').inner_text()
    assert page.locator('#year-controls').inner_text().startswith('Годы') and '(все)' in page.locator('#year-label').inner_text()
    assert page.locator('#family-mode-btn').inner_text() == 'Показать миграцию всей семьи'
    use(page, 'en')
    page.wait_for_function("document.querySelector('#timeline-graph .xtitle')?.textContent === 'Year'", timeout=15000)
    assert page.locator('#family-mode-btn').inner_text() == 'Show all family migration'
    tab(page, 'Map')
    page.wait_for_timeout(1500)
    assert page.errors == [] and page.console_errors == []


def test_branches_are_labelled_in_the_chosen_language(page):
    select_person(page, JAKUB)
    page.click('#branch-desc-btn')
    page.wait_for_function("document.querySelector('#branch-list').innerText.includes(\"Jakub Kowal's descendants\")",
                           timeout=10000)
    use(page, 'ru')
    page.wait_for_function("document.querySelector('#branch-list').innerText.includes('Потомки: Якуб Ковал')",
                           timeout=10000)
    use(page, 'en')
    assert "Jakub Kowal's descendants" in page.locator('#branch-list').inner_text()


def test_the_issues_list_is_reworded(page):
    use(page, 'ru')
    page.locator('#issues-panel .accordion-button').click()
    page.wait_for_timeout(600)
    assert 'Ранний брак' in page.locator('#issues-panel').inner_text()


def test_russian_text_does_not_overflow_the_sidebar_buttons(page):
    select_person(page, JAKUB)
    use(page, 'ru')
    page.wait_for_timeout(300)
    over = page.evaluate("""() => [...document.querySelectorAll('#panel-actions button, #reset-btn')]
        .filter(b => b.scrollWidth > b.clientWidth + 1).map(b => b.id + ': ' + b.innerText)""")
    assert over == []
    assert node_xy(page, JAKUB)                                                   # nodes still addressable
