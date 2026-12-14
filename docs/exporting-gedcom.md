# Getting your family tree out as a GEDCOM file

Family Tree Explorer reads **GEDCOM** (`.ged`), the standard interchange format for family trees
(5.5.1 is what it is tested with). Almost every genealogy program and website can export one. Menus
change from time to time, so treat the paths below as a guide and search the site's help for
"export GEDCOM" if one has moved.

| Where your tree lives | How to export |
|---|---|
| **Ancestry** | Open your tree, then the tree name menu → *Tree Settings* → *Export tree*. Wait for the file to be built, then download it. |
| **MyHeritage** | *Family tree* → *Manage trees* → *Export to GEDCOM* next to your tree. The download link may arrive by email. |
| **Gramps** | *Family Trees* → *Export…* → format *GEDCOM*. |
| **RootsMagic, Family Tree Maker, Legacy and other desktop programs** | *File* → *Export* → *GEDCOM*. |
| **FamilySearch** | FamilySearch does not export GEDCOM directly. Use a desktop program that syncs with it, then export from there. |

## Then

```bash
family-tree check my_tree.ged     # lists impossible ages, dates and other data problems
family-tree serve my_tree.ged     # opens http://127.0.0.1:8050
```

## Tips

- **Keep the file private.** A GEDCOM holds names, dates and addresses, often of living people. The app
  listens on your own computer only, unless you change `HOST`. Never commit your `.ged` to a public
  repository (this project's `.gitignore` excludes `data/*.ged`).
- **Places on the map.** Run `family-tree places my_tree.ged --geocode` once to look up coordinates; see
  the README, "Put your places on the map".
- **Mistakes in the data.** Fix them with a corrections file instead of editing the GEDCOM; see the README,
  "Correcting data errors".
- **Names in Cyrillic.** See the README, "Russian and English".
- **Something looks wrong?** Open an issue, but describe the problem with invented names and places, never
  your real data. See [CONTRIBUTING.md](../CONTRIBUTING.md).
