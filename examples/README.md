# Example files

A **fictional** family (25 people, 4 generations, 8 families), so you can see what the app does
without your own data. Nobody in it is real.

| File | What it is |
|---|---|
| `sample_family.ged` | the family tree, in GEDCOM format: open this one in any genealogy program too |
| `sample_places.json` | coordinates for its places, so the **Map** has something to draw |
| `sample_names_ru.json` | Russian spellings of the names, for the **RU** button |

```bash
family-tree serve examples/sample_family.ged \
    --places examples/sample_places.json --names examples/sample_names_ru.json
```

then open <http://localhost:8050>. `family-tree demo` does the same without typing the paths.
The copy that `demo` uses lives inside the package (`family_tree/sample/`); a test keeps the two identical.

Use this as a template for your own: see the main README, "Use your own family".
