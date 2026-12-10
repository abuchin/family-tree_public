# Plan: Russian version with an EN ⇄ RU toggle button

> **Status: implemented on branch `russian-translation`** (built on the restructured `main`, `family_tree/` package).
> User documentation is in the README ("Russian and English"). This file is the original plan, kept for the
> reasoning; where the build differs, this box says how.
>
> | Plan | As built |
> |---|---|
> | `src/` paths | The package is `family_tree/` on `main`; the app is built by `create_app()` and `FamilyData`. |
> | Catalogue as `translations/en.json`, `ru.json` | Python dicts in `family_tree/translations.py` (no packaging risk, importable by tests). |
> | `python -m src.names … --suggest` | `family-tree names FILE.ged [--write]`; drafts go to an `auto` section of the names file. |
> | Rename `'Unknown'` to a sentinel | The parser's value is unchanged and named `UNKNOWN`; it is translated only when displayed. |
> | Selection stores keys *instead of* text | It stores keys **and** the English text (`note` + `note_key`, a branch's `label` + `focus`/`relation`), so old stored selections and tests keep working. |
> | Move search server-side | Search still reads the graph's `elements`, matching both name fields (`full_name`, `full_name_ru`). |
> | Make the layout a function / cookie first paint | **Not done.** The page paints in `DEFAULT_LANG`, then switches to the saved choice a moment after load. |
> | Open questions | Defaults used: transliterated draft for unknown names; places not translated; no `?lang=` link. |
> | Plotly `ru` locale (modebar tooltips) | **Not done**; the chart toolbar tooltips stay English. |

Branch: `russian-translation`.

## 1. Goal and scope

One button in the sidebar switches the whole site between English and Russian:

1. **Interface**: every label, button, tab, tooltip, placeholder, plot title/axis, hover text, data-issue message, selection note and the browser tab title.
2. **People's names**: Cyrillic in RU mode (Jakub Kowal → Якуб Ковал), Latin in EN mode. This covers the tree node labels, the info panel, search results, the selection list, Timeline/Map rows and legends, and branch labels.
3. **Date wording**: display-only (ABT 1880 → ок. 1880, months in Russian). The GEDCOM text is never modified.

Out of scope for the first pass (see §9): translating place names, a third language, URL-based language routing.

Constraints that shape the design:
- The tree is parsed once at import time and held in a single gunicorn worker (`-w 1`), so per-visitor language must be a **browser-side choice**, not process state.
- Privacy: names are never sent to any external service. Name conversion is local only. (`places.py` already limits what it sends to the geocoder to place text.)
- No new runtime dependencies; Python stays pinned at 3.12.

## 2. Findings that drive the design

| # | Finding (file) | Consequence |
|---|---|---|
| F1 | All UI text is literal English in `app.py`, `callbacks.py`, `views.py`, `validator.py`, `events.py`, `selection.py`. | Need a string catalogue and `t()` lookup. |
| F2 | `app.layout` is a static object built at import. | Static labels must either be updated by a callback or the layout becomes a function. See §4.3. |
| F3 | Cytoscape labels come from `data(label)` (`stylesheet.py:19`), and `graph_builder._node_label` bakes the English name into each node. | Each node must carry both `label_en` and `label_ru`. The visible label is swapped client-side. |
| F4 | Search reads `full_name` from the `elements` State (`callbacks.py:~115`). | Search moves server-side over `person_data` so it can match both scripts. |
| F5 | `names` (id → name) is a single dict passed into `register_callbacks`/`register_view_callbacks` and used by `views.py` and `selection.py`. | Replace with `names_by_lang = {'en': {...}, 'ru': {...}}`. Callbacks pick one by the current language. |
| F6 | `'Unknown'` is both a data value (`gedcom_parser._parse_name`, `graph_builder`, `gedcom_parser:350`) and a display string. | Introduce an internal sentinel, translate only when rendering. |
| F7 | `selection.reduce` builds finished English strings stored in the browser Store (`"Jakub's descendants"`, notes). | Store keys and params, not text. Otherwise stored selections stay English after a switch. |
| F8 | `validator.py` returns finished English `kind`/`description`; the issue panel is built once at startup. | Return `kind` key plus params, then render per language. Rebuild the panel in a callback. |
| F9 | `EVENT_LABELS` in `events.py` is English and baked into event dicts at startup. | Keep the event `type` in the dict and resolve the label at render time. |
| F10 | `places.py:168` hardcodes `accept-language: en`. Cached labels in `sample_places.json` are English. | Place translation is deferred (§9). The country grouping on the map keeps using the English label. |
| F11 | Parser already decodes UTF-8 and strips the BOM. | Cyrillic input works today. |
| F12 | Tests have about 156 assertions on English text; the browser tests match tab names and button text. | Default language stays `en` so they pass unchanged. Add `ru` tests alongside. |

## 3. Name handling (the part that is new)

A person has two display names: `name_en` (Latin) and `name_ru` (Cyrillic). Both are computed at startup and stored on each node, so switching never recomputes anything.

### 3.1 Resolution order for `name_ru`

For each of given name, surname and maiden name, take the first source that has an answer:

1. **Per-person override** in `data/names_ru.json`, keyed by GEDCOM id. This is the human-curated answer and always wins.
2. **Name found in the GEDCOM itself**: a second `NAME` record with `TYPE`/`LANG` Russian, a GEDCOM 7 `TRAN` sub-record with `LANG ru`, or a `_RUSNAME` custom tag. Parsed into `Individual.name_ru`.
3. **Token dictionary** in `names_ru.json` (`given`: Jakub → Якуб, `surnames`: Kowal → Ковал). One entry fixes every person who shares the name.
4. **Rule-based transliteration** (Latin → Cyrillic) as the fallback, so nothing is ever blank.
5. If the stored name is **already Cyrillic**, it is used as-is for RU. For EN, the same chain runs in reverse using Cyrillic → Latin (BGN/PCGN-style).

Rule-based transliteration can't be right for English names (John → "Джон", not "Йохн"), and surname declension in Russian depends on gender (Kowal → Ковал, but a Polish *Kowalska* stays feminine). Because of that, the fallback is a **draft, not the final answer**. The tool in §3.3 exists to make review quick.

### 3.2 File format (`data/names_ru.json`, gitignored like the GEDCOM; `examples/sample_names_ru.json` committed for the sample)

```json
{
  "people":   {"@I1@": {"given": "Якуб", "surname": "Ковал"}},
  "given":    {"Jakub": "Якуб", "Rivka": "Ривка"},
  "surnames": {"Kowal": "Ковал", "Berg": "Берг"}
}
```

Loaded with `NAMES_FILE` (env var, mirrors `PLACES_FILE`). A missing file is fine: the fallback chain still works.

### 3.3 Helper CLI: `family_tree names data/tree.ged --write`

Reads the GEDCOM, runs the fallback chain, and writes proposed entries to `names_ru.json` marked `"source": "auto"`. Entries a human has edited are never overwritten (same rule as `manual` in `places.py`). It prints a short list of names the transliterator is unsure about, such as English given names, `th`, `w`, `x`, double consonants and Polish diacritics. This is purely local, with no network access.

### 3.4 Search

Typing in either script finds the person. Search compares against `name_en + ' ' + name_ru`, case-folded, with `ё`→`е` and diacritics folded (so `Kowal` finds `Kowal`, `ковал` finds Ковал and `elena` finds `Елена`).

## 4. Architecture

### 4.1 `family_tree/i18n.py` (new)

- `LANGS = ('en', 'ru')`, `DEFAULT_LANG` (env `DEFAULT_LANG`, default `en`).
- `t(key, lang, **params)`: looks up `translations/<lang>.json`, falls back to `en`, then to the key itself. It never raises, so a missing translation shows the English text instead of crashing.
- `plural(n, lang, one, few, many)`: Russian rules (1 / 2–4 / 5–20, with the 11–14 exception), English two-form.
- `display_date(raw, lang)`: ABT/BEF/AFT/BET/CAL/EST/FROM/TO and `JAN…DEC` → Russian, with the day-month-year order preserved and unknown text passed through untouched.
- `translit(text, to)`: the rule-based converters from §3.1.

### 4.2 Translation catalogue (`family_tree/translations/en.json`, `ru.json`)

Flat dotted keys (`sidebar.search.placeholder`, `issue.parent_too_young.desc`, `event.RESI`, `selection.branch.descendants`). Messages that contain numbers or case-dependent words are **whole-sentence templates** with `{named}` params, never concatenated fragments. Branch labels become `"Потомки: {name}"` / `"Предки: {name}"` (a genitive possessive can't be built by appending a suffix). Plural-sensitive messages use `plural` forms (`"{n} совпадение / совпадения / совпадений"`).

### 4.3 State and switching

- `dcc.Store(id='lang', storage_type='local', data=DEFAULT_LANG)`, so the choice survives reloads and later visits.
- **The button**: a `dbc.ButtonGroup` with `EN | RU` at the top of the sidebar (next to the title), the active language highlighted. One callback writes the Store.
- **Static labels** (sidebar headings, buttons, tabs, placeholders, legend, Timeline note): one callback with `Input('lang','data')` and many `Output(..., 'children'/'label'/'placeholder')`. This avoids rebuilding the layout and the Cytoscape component (which would reset pan/zoom).
- **Dynamic panels** (info panel, search results, selection list, branch list, filter text, year label, issues panel, family-mode button text): their existing callbacks gain `Input('lang','data')` and call `t(...)`.
- **Plots**: `build_timeline`, `build_map`, `build_family_timeline`, `build_family_map` take a `lang` argument. They resolve event labels, "Year", footers and hover text from it, and use `names_by_lang[lang]`.
- **Tree node labels**: each node carries `label_en`/`label_ru`. A clientside callback on `Input('lang','data')` sets `label` on every node through the Cytoscape instance (the app already reaches it via `el._cyreg.cy`) and uses `cy.batch`. Pan, zoom and positions are untouched.
- **Document**: a clientside callback sets `document.documentElement.lang` and `document.title`. The auth realm and 401 message stay English, since they run before any language is known.
- **First load**: the Store is read client-side, so the very first paint is the default language and then flips. To avoid a visible flash for returning RU users, make the layout a function that reads the `lang` cookie (set by the same callback) for initial server-side rendering. This is optional polish (Phase 7).

### 4.4 Data-model changes

| Module | Change |
|---|---|
| `gedcom_parser.py` | Add `Individual.name_ru`, `given_ru`, `surname_ru`, `maiden_ru` (empty by default). Parse alternate NAME/TRAN/`_RUSNAME`. Replace the `'Unknown'` literal with a module constant `UNKNOWN = ''`-style sentinel (F6). |
| `names.py` (new) | Load `names_ru.json`; implement §3.1 chain; produce `names_by_lang`. |
| `graph_builder.py` | Node data gets `label_en`, `label_ru`, `full_name_en`, `full_name_ru`, `lifespan_en/ru` (`b. 1880` → `р. 1880`). `label` initial value = default language. |
| `events.py` | Event dict keeps `type`. `label` is derived per language by `event_label(ev, lang)`. |
| `validator.py` | `Issue` gets `kind_key`, `desc_key`, `params`; the English text is produced by `t()` so the existing English tests keep passing. |
| `selection.py` | Branch labels, notes and caps use `{key, params}` structures. `callbacks` renders them. |
| `views.py` | Thread `lang`; remove literals; use `display_date`. |
| `app.py` | Language Store, toggle button, catalogue-driven labels. |

## 5. Phased steps (each one ends green on `pytest`)

**Phase 0: housekeeping.** Commit this plan. Confirm the baseline: run `pytest` (and the browser suite if Playwright is installed) on the new branch and note the pass count.

**Phase 1: i18n core, no UI change.**
- Add `i18n.py`, `translations/en.json`, empty `ru.json`.
- Unit tests: `plural` for 1, 2, 4, 5, 11, 12, 21, 22, 25 in ru; `t` fallback chain; catalogue key parity once `ru.json` is filled (a test that fails when keys differ or a `{param}` is missing in a translation).

**Phase 2: extract English strings into the catalogue (behaviour-preserving).**
- Go module by module: `app.py` → `callbacks.py` → `events.py` → `views.py` → `validator.py` → `selection.py`.
- Fix the `'Unknown'` sentinel (F6) first, because other changes depend on it.
- Gate: all 156 existing text assertions pass with no edits.

**Phase 3: names pipeline.**
- `names.py`, parser changes, `sample_names_ru.json` for the demo family, and the `--suggest` CLI.
- Transliteration tables (Latin→Cyrillic including Polish/German digraphs, and the reverse).
- Tests: override > GEDCOM > dictionary > transliteration order; Cyrillic input stays Cyrillic in RU and is romanised in EN; `ё`/`е` folding; a person with no name shows the localised "Unknown".

**Phase 4: the switch.**
- Language Store, `EN | RU` button, static-label callback, extra `Input('lang')` on the dynamic callbacks, `names_by_lang` plumbing, clientside Cytoscape label swap, server-side bilingual search.
- Fix F7/F8: keys-not-text for selection and issues.

**Phase 5: Russian translations.**
- Fill `ru.json`: labels, 14 event types, 6 issue types, plural templates, genitive branch labels, `display_date` tables.
- Native-speaker review pass, specifically for the issue messages and map/timeline text, which are the least conventional.

**Phase 6: tests for Russian.**
- In-process callback tests (the `sample_app` fixture) for `lang='ru'`: info panel, search counts with 1/2/5 results, branch label, selection list, issues panel, Timeline/Map figure titles and hover text.
- Browser tests: click `RU`, assert tab labels and a Cyrillic node name; reload and assert the choice persisted; click `EN` and assert it returns; assert **no console errors and no "Invalid prop"** (the existing guard in `test_browser.py:27`).
- Make the existing browser tests set `lang=en` explicitly so they can't be affected by stored state.

**Phase 7: polish and docs.**
- Cyrillic-capable font stack (the Darkly theme's default is fine, but check Cytoscape node text width: Russian names are ~15% longer, so check `NODE_WIDTH=112` and text wrapping in `stylesheet.py`).
- Cookie-backed first paint (optional, §4.3), `<html lang>`, Plotly's `ru` locale bundle for the modebar (optional).
- README: how the language button works, `names_ru.json` format, the `--suggest` workflow, `DEFAULT_LANG` and `NAMES_FILE`. Add `DEFAULT_LANG` and `NAMES_FILE` to `render.yaml` and `.env.example`.

## 6. Test strategy summary

- Keep every existing test passing unchanged (default language `en`).
- New unit tests: `i18n`, `names`/transliteration, `display_date`, catalogue parity.
- New callback tests: one per dynamic panel in `ru`.
- New browser tests: switch, persist, search in both scripts, Cyrillic labels in the tree, Timeline/Map in Russian.
- A guard test that scans `family_tree/` for new user-facing string literals in `html.*`/`dbc.*` calls is tempting but noisy; skip it and rely on review.

## 7. Risks

| Risk | Mitigation |
|---|---|
| Transliteration gives wrong Russian for English given names (John, Elizabeth) | Dictionary tier plus `--suggest` review list; `auto` entries flagged; the manual override always wins. |
| Gender-dependent surname forms | Per-person override; the dictionary can hold different forms per id. Don't auto-inflect. |
| Clientside label swap vs. Dash re-render of `elements` | Swap through `cy.data()` and re-apply after any `elements` change; browser test covers a switch followed by a search and a reset. |
| Stored selection from an older session has English text | `selection.fresh()` already fills missing keys (`selection.py:45`); add a migration that converts old text labels to keys or drops them. |
| Longer Russian text overflows buttons and node boxes | Phase 7 visual check; `ButtonGroup` already wraps. |
| Layout callbacks with many `Output`s get unwieldy | Group static labels into one table (`{component_id: (prop, key)}`) and generate the callback from it. |

## 8. Rough effort

Phases 1–2 are the largest (string extraction across six modules). Phase 3 is medium and self-contained. Phases 4–6 are medium. Phase 5 depends on translation review time.

## 9. Deferred / optional

- **Place names in Russian**: add `label_ru` to the places cache (`accept-language: ru` for a second geocode pass, or manual entries) and show it on the map and in the info panel. The map's country grouping would need a language-independent key.
- Russian **occupation** and **free-text notes**: left as written in the GEDCOM unless the person has a `names_ru`-style override (could be a later `fields` section).
- A third language: the catalogue design supports it by adding `translations/<code>.json`, a `plural` rule and a button entry.

## 10. Open questions for the owner

1. For English-only given names with no known Russian form, is a **transliterated draft** acceptable in RU mode until reviewed, or should RU mode show the Latin name instead?
2. Should **place names** be included in the first release?
3. Should the language also be selectable by URL (`?lang=ru`) so a link can be shared in Russian?
