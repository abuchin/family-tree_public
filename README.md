# Family Tree Explorer

Explore a GEDCOM family tree as an interactive **Tree**, **Timeline** and **Map** that share one selection:
find a grandparent, follow where they lived in date order, add their siblings and see where their lives
diverged. Built with [Dash](https://dash.plotly.com/), [Cytoscape.js](https://js.cytoscape.org/) and
[Plotly](https://plotly.com/python/).

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Dash](https://img.shields.io/badge/dash-2.17-informational)
![License](https://img.shields.io/badge/license-MIT-green)

## Screenshots

Taken from the built-in sample family (fictional people).

**Tree**: click anyone to see their details, then extend the selection to parents, siblings, children or all descendants.

![Family tree](docs/images/tree.png)

**Timeline**: births, marriages and deaths on one axis; hollow markers are approximate dates.

![Timeline](docs/images/timeline.png)

**Map**: where people were born and where they lived or died; "Show all family migration" draws every route at once.

![Map of family migration](docs/images/map.png)

## Features

- **Tree** — a zoomable, searchable T-bar family tree; hover a person to light up their immediate family.
- **Timeline** — one row per person with births, marriages, residences, censuses, immigration and deaths in
  date order. Dates stay exactly as written (hollow markers are approximate, e.g. `ABT 1910`).
- **Map** — each person's journey from where they were born to where they died or live now, with an arrow.
  The line between two places connects known events; the real route is unknown.
- **Relatives and branches** — add parents, siblings, children or all descendants to the selection, or turn a
  person's line into a named branch and compare branches side by side, each in its own colour.
- **Years** — a slider limits the Timeline and Map together, to see where different parts of the family lived
  at the same time. **Show all family migration** draws everyone's moves at once.
- **Data checks** — impossible ages, early marriages and date errors are listed, and a JSON file of corrections
  can fix them without touching your GEDCOM.
- **English and Russian** — an **EN | RU** button switches the whole interface *and* people's names
  (Якуб Ковал / Jakub Kowal). See [Russian and English](#russian-and-english).
- **Private by default** — listens on `127.0.0.1`; set a password for anything shared.

## Install

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install .                  # from a checkout of this repository
pip install ".[deploy]"        # ...plus gunicorn, for serving to other people
```

Python 3.11 or later. The `family-tree` command is then on your path (or run `python -m family_tree`).

## Quick start: no file needed

```bash
family-tree demo
```

opens a **fictional** family at <http://localhost:8050>. Click a person, switch between **Tree**, **Timeline**
and **Map**, and try *Show all family migration*. It includes one deliberate data error so the *Data Issues*
panel has something to show.

The same family is in [`examples/`](examples/) as plain files (`sample_family.ged` plus its places and Russian
names), if you would like to look at the GEDCOM or use it as a template:

```bash
family-tree serve examples/sample_family.ged --places examples/sample_places.json --names examples/sample_names_ru.json
```

## Use your own family

Export a GEDCOM 5.5.1 file from MyHeritage, Ancestry, Gramps or similar (step by step:
[Getting your tree out as a GEDCOM file](docs/exporting-gedcom.md)), then:

```bash
family-tree serve my_tree.ged
```

### Put your places on the map

The map needs coordinates for place names. Look them up once; the answers are cached in a JSON file:

```bash
family-tree places my_tree.ged                 # report which places still need coordinates
family-tree places my_tree.ged --geocode       # look them up (about one request per second)
family-tree serve  my_tree.ged                 # uses data/places.json
```

**What is sent:** only place names, to [OpenStreetMap Nominatim](https://nominatim.org/). Free-text notes that
happen to be in a place field, numbers and ids, and street addresses (numbered parts and named streets) are
never sent; those places are listed as *skipped* for you to fill in by hand. Nominatim asks every client to
identify itself: by default a generic name is sent, and nothing about you. To add your own contact:

```bash
family-tree places my_tree.ged --geocode --user-agent "my-tree/1.0 (me@example.com)"
```

The lookup is keyed by the place text exactly as written in the GEDCOM. Fix a wrong match once by editing its
entry in `data/places.json` and setting `"source": "manual"`; a later run never overwrites manual entries, and
every relative recorded there picks the change up. Use `--places FILE` or `PLACES_FILE` for another location.

### Correcting data errors

`family-tree check my_tree.ged` lists problems such as a parent younger than their child. To fix them without
editing the GEDCOM, write a small JSON file:

```json
{
  "individuals": {
    "@I123@": {"birth_year": 1875, "birth_date": "ABT 1875",
               "reason": "stored 1920 is a placeholder; children born 1900-1910"},
    "@I7@":   {"birth_year": null, "birth_date": "", "reason": "copy-paste of the father's date"}
  },
  "remove_children": { "@F456@": ["@I789@"] }
}
```

`individuals` replaces a person's birth year and date text (`null` / `""` clears it); `remove_children` unlinks a
child that is mis-linked to the wrong family. Then:

```bash
family-tree check my_tree.ged --corrections fixes.json     # what remains
family-tree serve my_tree.ged --corrections fixes.json     # or set CORRECTIONS_FILE
```

Corrections are applied after parsing, so your GEDCOM is never modified, and the Timeline's birth event is kept
in step with the Tree.

## Using the app

| Action | Result |
|---|---|
| **Click a person** (Tree) | Opens their details and makes them the selection |
| **Hover a person** | Highlights their parents, partners, children and siblings |
| **Search by name** | Highlights matches; click one to centre the graph on them |
| **Timeline / Map** buttons, or the tabs | Switch view; the selection carries over |
| **Click a Timeline event** | Opens that person and rings the event's place on the Map |
| **Click a place on the Map** | Filters the Timeline to it and lists who was recorded there |
| **Reset View** | Clears the selection, search and year range |

**Exploring relatives.** With a person selected, *Add to selection* adds their *Parents*, *Siblings*,
*Children* or *All descendants* (one row / route each, in a colour of their own, which also rings them in the
Tree). The *Selected* list lets you focus or remove people; *Only this person* starts over.

**Comparing branches.** *↓ descendants* or *↑ ancestors* turns the person and their line into a named branch.
Pick someone else and start a second branch: the Timeline groups each branch's rows and the Map draws one set
of arrows per branch, each in its branch colour with a legend. Branches can overlap where lines intermarry;
shared people take the first branch's colour.

**Years.** The slider above the Timeline and Map limits both to a range. Inside a range a journey runs from the
first to the last located event in it; undated events are hidden.

## Russian and English

The **EN | RU** button at the top of the sidebar switches everything at once: labels, buttons, tabs, the
Timeline and Map text, the data-issues list, the dates (`ABT 1880` becomes `ок. 1880`) and **people's names**.
The choice is remembered in the browser, so each visitor has their own, and the tree keeps its position and
selection when you switch. Search matches a name in either script, so `ковал` and `Kowal` find the same person.
Set `DEFAULT_LANG=ru` to open in Russian the first time.

**Names.** A person's Russian name is the first of these that has an answer:

1. a per-person entry in your names file;
2. a Russian name recorded in the GEDCOM itself (`1 _RUSNAME Иван /Петров/`, or a GEDCOM 7 `2 TRAN` with `3 LANG ru`);
3. the file's word lists, where one entry fixes everyone who shares a name;
4. a drafted spelling saved by `family-tree names --write`;
5. automatic transliteration, so nobody is ever blank.

Names that are already Cyrillic stay as written in Russian and are romanised for English. Automatic
transliteration is only a **draft**: it cannot know that *John* is *Джон*. Review the drafts like this:

```
family-tree names my_tree.ged              # list the names not covered yet, with drafts (* = check it)
family-tree names my_tree.ged --write      # save the drafts into data/names_ru.json ("auto" section)
```

Edit the file, and move a corrected entry up into `given` / `surnames` (your edits are never overwritten):

```json
{
  "people":   {"@I1@": {"given": "Яков", "surname": "Ковальский", "en": {"given": "Jacob"}}},
  "given":    {"Jakub": "Якуб"},
  "surnames": {"Kowal": "Ковал"},
  "auto":     {"given": {"Rivka": "Ривка"}, "surnames": {}}
}
```

`people` is keyed by GEDCOM id and wins over everything; its optional `en` object sets the Latin spelling.
Use `--names FILE` or `NAMES_FILE` for another location. Names are converted on your machine and are never sent
anywhere. Names of **places** are shown as recorded (translating them is not supported yet).

## Commands

| Command | Purpose |
|---|---|
| `family-tree serve FILE.ged` | Explore a GEDCOM file. `--places FILE`, `--corrections FILE`, `--names FILE`, `--host`, `--port`, `--debug` |
| `family-tree demo` | Explore the bundled fictional sample |
| `family-tree places FILE.ged` | Report or look up place coordinates (`--geocode`, `--limit N`, `--user-agent TEXT`) |
| `family-tree check FILE.ged` | List data-quality problems (`--corrections FILE`, `--strict` to exit 1 if any) |
| `family-tree names FILE.ged` | Review the Russian spellings of names (`--names FILE`, `--write` to save drafts) |

`--debug` turns on hot reload and the Flask debugger. The debugger can run arbitrary code, so it is **ignored,
with a warning, unless the host is a loopback address**.

### Configuration

Everything can also come from the environment or a `.env` file (see `.env.example`):

| Variable | Meaning | Default |
|---|---|---|
| `GED_FILE` | GEDCOM file | `data/family_tree.ged` |
| `PLACES_FILE` | place coordinates | `data/places.json` |
| `CORRECTIONS_FILE` | JSON corrections | none |
| `NAMES_FILE` | Russian name spellings | `data/names_ru.json` if it exists |
| `DEFAULT_LANG` | language before a visitor chooses (`en` or `ru`) | `en` |
| `APP_PASSWORD` | HTTP Basic password (any username) | none: open |
| `GEOCODER_USER_AGENT` | identity sent to Nominatim | generic |
| `HOST`, `PORT`, `DEBUG` | development server | `127.0.0.1`, `8050`, off |

## Deploying

```bash
pip install ".[deploy]"
GED_FILE=my_tree.ged PLACES_FILE=places.json APP_PASSWORD=choose-one \
  gunicorn family_tree.wsgi:server -b 0.0.0.0:8050 -w 1
```

Use **one worker**: the parsed tree is held in process memory. The included `Procfile` and `render.yaml` use the
same command. Always set `APP_PASSWORD` on anything other people can reach, and **do not commit your GEDCOM
file**: it describes real people (`data/*.ged` and `data/places.json` are git-ignored on purpose).

From Python, build the app yourself:

```python
from family_tree.app import create_app

app = create_app("my_tree.ged", places_file="places.json", password="choose-one")
server = app.server          # a Flask app, for any WSGI server
```

## Development

```bash
pip install -e ".[dev,browser]"
playwright install chromium            # not needed if Google Chrome is installed

pytest -m "not browser"                # fast tests (a few seconds)
pytest tests/browser                   # end-to-end tests in a real browser (about two minutes)
ruff check family_tree tests
```

The browser tests start the app themselves with the bundled sample and skip automatically when Playwright or a
browser is missing.

```
family_tree/
├── cli.py            # the `family-tree` command
├── app.py            # create_app(): builds the Dash app and password protection
├── wsgi.py           # `server` for gunicorn
├── data.py           # load_family(): parse -> correct -> lay out -> validate
├── layout.py         # the page: sidebar, tabs, panes
├── callbacks.py      # tree/search callbacks and the Timeline/Map/panel callbacks
├── selection.py      # every selection change as a pure, tested action
├── relations.py      # parents, siblings, children, descendants, ...
├── views.py          # Timeline and Map figures (Plotly)
├── events.py         # per-person event lists
├── i18n.py           # t(), Russian plural forms, date wording
├── translations.py   # the English and Russian interface text
├── names.py          # names in two scripts: names file, transliteration, `names` command
├── places.py         # place lookup and geocoder
├── gedcom_parser.py  # GEDCOM 5.5.1 parser
├── corrections.py    # JSON corrections
├── validator.py      # data-quality checks
├── layout_utils.py   # generations and tree layout
├── graph_builder.py  # Cytoscape elements
├── stylesheet.py     # Cytoscape styles
├── components.py     # small shared UI pieces
├── assets/           # browser-side JavaScript
└── sample/           # the fictional sample family
```

### How it works

**Pipeline.** `load_family` parses the file, applies corrections, ranks generations, computes node positions,
builds the Cytoscape elements and runs the data checks. `create_app` takes the result, so nothing happens at
import time.

**Family hub nodes.** The graph uses invisible *family connector nodes* (`fam_*`) rather than person-to-person
edges, which gives a clean T-bar layout and separate styling for spousal and parent-child links:

```
Husband ──spousal──► ● ──parent-child──► Child
Wife    ──spousal──► ▲
```

**Generations.** Kahn's algorithm (longest-path variant) ranks every individual, then both spouses of each family
are put in the same generation, so a spouse who married in is not drawn in the top row. Children always sit
below their parents.

**Selection.** The Tree, Timeline and Map render from one `selection` (people, focus, place filter, branches,
year range). Every change is an action handled by the pure function `selection.reduce`; the single Dash callback
only translates clicks into actions, which keeps the logic testable without a browser.

**Language.** Every piece of text goes through `i18n.t(key, lang, **params)`, with the English and Russian
catalogues in `translations.py`; a value is a template, or a dict of plural forms (`one`/`few`/`many`) chosen
by `n`. A test fails if a key is missing in either language or a placeholder differs. The tree is built once
with both names on each node (`label_en`, `label_ru`) and a browser-side function swaps them, so switching never
rebuilds the graph. Selection state stores message keys (`note_key`, a branch's `focus`/`relation`) and not
finished sentences, so a stored selection re-renders in the other language. To add a language: a dict in
`translations.py`, an entry in `i18n.LANGS`, a plural rule, and a button in `layout.language_buttons`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full guide (and please never share real family data in
issues or tests). In short:

1. Fork the repository and create a feature branch.
2. Add or update tests for your change (`pytest -m "not browser"`, and `pytest tests/browser` for UI changes).
3. Run `ruff check family_tree tests`.
4. Open a pull request with a clear description of the change.

## License

MIT — see [LICENSE](LICENSE).
