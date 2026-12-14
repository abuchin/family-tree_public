# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Added
- `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue and pull-request templates, Dependabot.
- GitHub Actions CI: lint and unit tests on Python 3.11 and 3.13, browser tests, and a package build check.
- Project links (`[project.urls]`) in `pyproject.toml`.
- README screenshots of the Tree, Timeline and Map views (`docs/images/`).
- `examples/`: the sample family as plain files (GEDCOM, places, Russian names), easy to find and try.
- **EN | RU button.** Switches the whole interface and people's names between English and Russian:
  labels, tabs, Timeline and Map text, data issues, dates (`ABT 1880` -> `ок. 1880`), with correct
  Russian plural forms. The choice is remembered per browser; `DEFAULT_LANG` sets the first language.
- Names in two scripts: a names file (`--names` / `NAMES_FILE`), Russian names recorded in the GEDCOM
  (`_RUSNAME`, `TRAN` with `LANG ru`), and automatic transliteration as a draft. Search matches either script.
- `family-tree names` lists names that still need a Russian spelling and can save drafts for review.
- `UNKNOWN` marker in the parser, so the translated "Неизвестно" / "Unknown" is applied only when displaying.

### Changed
- Docs: new guide *Getting your tree out as a GEDCOM file*; the Russian design note moved to
  `docs/design/russian-interface.md`.
- A test no longer uses a place string copied from real data (an invented place with the same shape).
- Branch labels and selection notes are stored as keys plus values (the English text is still kept), so they
  can be re-worded when the language changes.

## [0.1.0] - 2026-12-08

First packaged release. Tested on Python 3.11 and 3.13.

### Added
- **Tree, Timeline and Map** views that share one selection. Select a person once and follow their
  events in date order and their places on a map.
- **Whole-family migration** mode, and a **year-range** slider that limits the Timeline and Map together.
- **Add relatives** (parents, siblings, children, descendants) to the selection, and **compare branches**
  side by side, each in its own colour.
- Events parsed from GEDCOM (birth, death, burial, residence, census, immigration, ...) with dates kept
  exactly as written, including approximate ones such as "ABT 1910".
- Place lookup (`family-tree places --geocode`) using OpenStreetMap Nominatim. Only place names are sent;
  free-text notes, ids and street addresses never are.
- The `family-tree` command: `serve`, `demo` (a bundled fictional family), `places` and `check`.
- Data corrections from a JSON file (`--corrections` / `CORRECTIONS_FILE`).
- `create_app()` application factory and `family_tree.wsgi:server` for gunicorn.
- Optional HTTP Basic password (`APP_PASSWORD`).

### Changed
- The development server listens on `127.0.0.1` with the debugger off by default.
- Package renamed from `src` to `family_tree`.
