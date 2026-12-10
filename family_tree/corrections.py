"""Post-parse corrections for known data errors in a GEDCOM file.

Corrections are applied after parsing, so the source GEDCOM stays pristine, and
they come from a small JSON file you point at (``--corrections FILE`` or the
``CORRECTIONS_FILE`` environment variable) rather than from the code, so an
installed copy never needs editing.  Example::

    {
      "individuals": {
        "@I123@": {"birth_year": 1875, "birth_date": "ABT 1875",
                   "reason": "stored 1920 is a placeholder; children born 1900-1910"},
        "@I7@":   {"birth_year": null, "birth_date": "",
                   "reason": "copy-paste of the father's date; real date unknown"}
      },
      "remove_children": {
        "@F456@": ["@I789@"]
      }
    }

``individuals``
    Replaces a person's birth year and date text (``null`` / ``""`` clears a bad
    date).  The birth *event* shown on the Timeline is kept in step.
``remove_children``
    Unlinks children that are mis-linked to the wrong family.

``family-tree check FILE.ged --corrections FILE.json`` shows which data issues
remain after corrections.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .gedcom_parser import Event, Family, Individual


@dataclass
class Corrections:
    #: person id -> (new birth year or None, new birth date text, reason)
    individuals: dict[str, tuple[int | None, str, str]] = field(default_factory=dict)
    #: family id -> ids of children to unlink from that family
    remove_children: dict[str, set[str]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.individuals or self.remove_children)


def load_corrections(path: str) -> Corrections:
    """Read a corrections JSON file, with clear errors for malformed content."""
    try:
        with open(path, encoding='utf-8') as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        raise FileNotFoundError(f'Corrections file not found: {path}') from None
    except json.JSONDecodeError as exc:
        raise ValueError(f'Corrections file {path} is not valid JSON: {exc}') from None
    return parse_corrections(raw, source=path)


def parse_corrections(raw: object, source: str = 'corrections') -> Corrections:
    if not isinstance(raw, dict):
        raise ValueError(f'{source}: expected a JSON object with "individuals" and/or "remove_children"')
    unknown = set(raw) - {'individuals', 'remove_children'}
    if unknown:
        raise ValueError(f'{source}: unknown key(s) {sorted(unknown)}; '
                         'expected "individuals" and/or "remove_children"')
    out = Corrections()
    for pid, spec in (raw.get('individuals') or {}).items():
        if not isinstance(spec, dict):
            raise ValueError(f'{source}: individuals[{pid!r}] must be an object')
        year = spec.get('birth_year')
        if year is not None and (isinstance(year, bool) or not isinstance(year, int)):
            raise ValueError(f'{source}: individuals[{pid!r}].birth_year must be a whole number or null')
        out.individuals[pid] = (year, str(spec.get('birth_date') or ''), str(spec.get('reason') or ''))
    for fid, children in (raw.get('remove_children') or {}).items():
        if not isinstance(children, list) or not all(isinstance(c, str) for c in children):
            raise ValueError(f'{source}: remove_children[{fid!r}] must be a list of person ids')
        out.remove_children[fid] = set(children)
    return out


def _sync_birth_event(ind: Individual) -> None:
    """Make the person's BIRT event agree with their corrected birth date.

    The Timeline and Map read ``ind.events``, while the Tree and person panel
    read ``ind.birth_date``; without this a corrected (or cleared) date would
    still appear with its original, wrong value in the event views.
    """
    births = [e for e in ind.events if e.type == 'BIRT']
    if births:
        births[0].date = ind.birth_date or ''
    elif ind.birth_date:
        ind.events.insert(0, Event(type='BIRT', date=ind.birth_date,
                                   place=ind.birth_place, person_id=ind.id))


def apply(
    individuals: dict[str, Individual],
    families: dict[str, Family],
    corrections: Corrections | None = None,
) -> tuple[dict[str, Individual], dict[str, Family], list[str]]:
    """Apply *corrections* in place.

    Returns the (mutated) individuals and families plus a human-readable log of
    every change made, with a warning for each id that is not in the data.
    """
    log: list[str] = []
    if not corrections:
        return individuals, families, log

    for ind_id, (new_year, new_date, reason) in corrections.individuals.items():
        ind = individuals.get(ind_id)
        if not ind:
            log.append(f'WARNING: {ind_id} not found in parsed data')
            continue
        old_year, old_date = ind.birth_year, ind.birth_date
        ind.birth_year = new_year
        ind.birth_date = new_date
        _sync_birth_event(ind)
        log.append(
            f'FIXED {ind.full_name} ({ind_id}): '
            f'birth {old_date!r} ({old_year}) → {new_date!r} ({new_year}). '
            f'Reason: {reason}'
        )

    for fam_id, child_ids_to_remove in corrections.remove_children.items():
        fam = families.get(fam_id)
        if not fam:
            log.append(f'WARNING: family {fam_id} not found')
            continue
        for child_id in sorted(child_ids_to_remove):
            if child_id in fam.child_ids:
                child      = individuals.get(child_id)
                child_name = child.full_name if child else child_id
                fam.child_ids.remove(child_id)
                if child and fam_id in child.famc:
                    child.famc.remove(fam_id)
                husb = individuals.get(fam.husband_id or '')
                wife = individuals.get(fam.wife_id or '')
                log.append(
                    f'UNLINKED {child_name} ({child_id}) from family {fam_id} '
                    f'(husband: {husb.full_name if husb else "?"}, '
                    f'wife: {wife.full_name if wife else "?"})'
                )
            else:
                log.append(f'WARNING: {child_id} is not a child of {fam_id}')

    return individuals, families, log
