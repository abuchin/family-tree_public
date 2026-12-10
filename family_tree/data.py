"""Load a GEDCOM file into everything the app needs.

``load_family`` is the one-time pipeline: parse, apply corrections, rank
generations, lay out the tree, build the graph elements and run the data-quality
checks.  The result is a plain :class:`FamilyData`, so the app, the CLI and the
tests can all build it explicitly instead of relying on import-time side effects.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .corrections import Corrections, apply as apply_corrections
from .events import build_person_events
from .gedcom_parser import UNKNOWN, Family, Individual, parse_gedcom
from .graph_builder import build_elements
from .i18n import LANGS, t
from .layout_utils import FamilyTreeLayout, compute_generations
from .names import NameBook
from .relations import Relations
from .validator import Issue, run_checks


@dataclass
class FamilyData:
    individuals:   dict[str, Individual]
    families:      dict[str, Family]
    generations:   dict[str, int]
    positions:     dict[str, dict]
    elements:      list[dict]                   # Cytoscape nodes + edges
    issues:        list[Issue]
    person_events: dict[str, list[dict]]        # id -> chronological events
    relations:     Relations
    names:         dict[str, str]               # id -> display name
    person_data:   dict[str, dict]              # id -> node data (for the person panel)
    year_bounds:   tuple[int, int]              # slider range: data span, in whole decades
    corrections_log: list[str]
    names_by_lang: dict[str, dict[str, str]] = field(default_factory=dict)   # lang -> id -> display name
    name_book:     NameBook = field(default_factory=NameBook)

    def names_for(self, lang: str) -> dict[str, str]:
        """id -> display name in *lang* ('en' or 'ru'); English if that language is not loaded."""
        return self.names_by_lang.get(lang) or self.names

    @property
    def total_people(self) -> int:
        return len(self.individuals)

    @property
    def total_families(self) -> int:
        return len(self.families)


def year_bounds_for(person_events: dict[str, list[dict]]) -> tuple[int, int]:
    """The data's span of years rounded out to whole decades (a default if there are none)."""
    years = [e['year'] for evs in person_events.values() for e in evs if e['year'] is not None]
    if not years:
        return (1800, 2000)
    return ((min(years) // 10) * 10, -(-max(years) // 10) * 10)


def names_by_language(individuals: dict[str, Individual], book: NameBook) -> dict[str, dict[str, str]]:
    """``{'en': {id: name}, 'ru': {id: name}}``; a person with no name gets the translated 'Unknown'."""
    out: dict[str, dict[str, str]] = {}
    for lang in LANGS:
        out[lang] = {}
        for ind in individuals.values():
            full = book.full_name(ind, lang)
            out[lang][ind.id] = t('unknown', lang) if full == UNKNOWN else full
    return out


def load_family(ged_file: str, corrections: Corrections | None = None,
                names: NameBook | None = None) -> FamilyData:
    """Run the whole pipeline on *ged_file*.  *names* holds Russian spellings (see ``names.py``)."""
    individuals, families = parse_gedcom(ged_file)
    individuals, families, log = apply_corrections(individuals, families, corrections)
    book          = names or NameBook()
    generations   = compute_generations(families)
    positions     = FamilyTreeLayout(individuals, families, generations).compute()
    elements      = build_elements(individuals, families, generations, positions, book)
    person_events = build_person_events(individuals, families)
    return FamilyData(
        individuals=individuals, families=families, generations=generations,
        positions=positions, elements=elements,
        issues=run_checks(individuals, families),
        person_events=person_events, relations=Relations(individuals, families),
        names={i.id: i.full_name or UNKNOWN for i in individuals.values()},
        person_data={e['data']['id']: e['data'] for e in elements
                     if 'source' not in e['data'] and not e['data']['id'].startswith('fam_')},
        year_bounds=year_bounds_for(person_events),
        corrections_log=log,
        names_by_lang=names_by_language(individuals, book), name_book=book,
    )
