# Contributing

Thanks for helping! Bug reports, fixes, translations and new ideas are all welcome.

## Never share real family data

A GEDCOM file holds names, dates, addresses and sometimes notes about living people.
**Do not paste real data into issues, pull requests, tests, screenshots or commit messages.**
If you need to show a problem, shrink it to a few lines with invented names and places
(`family-tree demo` and `examples/` show the shape). `family-tree check FILE.ged` can help find the
offending record on your own machine.

## Set up

```bash
git clone https://github.com/abuchin/family-tree_public.git
cd family-tree_public
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev,browser]"
playwright install chromium        # not needed if Google Chrome is installed
```

Python 3.11 or later; CI runs 3.11 and 3.13.

## Before you open a pull request

```bash
pytest -m "not browser"            # a few seconds
pytest tests/browser               # about two minutes; run it for any UI change
ruff check family_tree tests
```

- Add or update a test for your change. A test that still passes when the bug is reintroduced is not
  testing the bug.
- Use invented data in tests and fixtures.
- Add a line to `CHANGELOG.md` under **Unreleased**.
- Keep a pull request to one change; explain *why* in the description.

## Adding a language

The interface is translated in `family_tree/translations.py`; see "Russian and English" in the README and
the checklist at the end of "How it works". Plural rules live in `family_tree/i18n.py`.

## Reporting a security problem

Please do not open a public issue; see [SECURITY.md](SECURITY.md).

By contributing you agree that your work is released under the [MIT License](LICENSE).
