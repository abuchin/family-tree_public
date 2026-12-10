"""Data-quality checks for GEDCOM-derived genealogical data.

Each check produces an ``Issue`` with a severity of ``'error'`` (clearly wrong)
or ``'warning'`` (suspicious but possible).  Issues are surfaced in the
sidebar's collapsible panel and can be clicked to highlight the relevant node.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from .gedcom_parser import Individual, Family, _extract_year

MAX_LIFESPAN     = 120   # years — above this is likely a data entry error
MIN_MARRIAGE_AGE = 15    # below this flags as an early marriage
MIN_PARENT_AGE   = 13    # below this flags as an impossible parent age
MAX_PARENT_AGE   = 80    # above this flags as a suspicious parent age


@dataclass
class Issue:
    kind:        str   # category label shown in the UI
    node_id:     str   # individual GEDCOM ID to highlight on click
    name:        str   # display name of the person
    description: str   # human-readable problem description
    severity:    str   # 'error' | 'warning'
    # Language-neutral form of the same message: a catalogue key (``issue.<key>``) and the
    # values it mentions.  ``kind`` / ``description`` above are the English rendering of it.
    key:         str = ''
    params:      dict = field(default_factory=dict)


def run_checks(
    individuals: dict[str, Individual],
    families:    dict[str, Family],
) -> list[Issue]:
    """Run all data-quality checks and return a deduplicated, sorted issue list."""
    issues: list[Issue] = []

    # ── Per-individual checks ──────────────────────────────────────────────
    for ind in individuals.values():
        if not ind.birth_year or not ind.death_year:
            continue
        age = ind.death_year - ind.birth_year
        if age < 0:
            issues.append(Issue(
                kind='Death before birth',
                node_id=ind.id,
                name=ind.full_name,
                description=f'Born {ind.birth_year}, died {ind.death_year}',
                key='death_before_birth', params={'birth': ind.birth_year, 'death': ind.death_year},
                severity='error',
            ))
        elif age > MAX_LIFESPAN:
            issues.append(Issue(
                kind='Excessive lifespan',
                node_id=ind.id,
                name=ind.full_name,
                description=f'Lived {age} years ({ind.birth_year}–{ind.death_year})',
                key='excessive_lifespan',
                params={'n': age, 'age': age, 'birth': ind.birth_year, 'death': ind.death_year},
                severity='warning',
            ))

    # ── Per-family checks ──────────────────────────────────────────────────
    for fam in families.values():
        marr_year = _extract_year(fam.marr_date) if fam.marr_date else None

        for spouse_id in [fam.husband_id, fam.wife_id]:
            if not spouse_id:
                continue
            ind = individuals.get(spouse_id)
            if not ind:
                continue

            if marr_year and ind.birth_year:
                age_at_marr = marr_year - ind.birth_year
                if age_at_marr < MIN_MARRIAGE_AGE:
                    issues.append(Issue(
                        kind='Early marriage',
                        node_id=ind.id,
                        name=ind.full_name,
                        description=f'Married at age {age_at_marr} (in {marr_year})',
                        key='early_marriage', params={'n': age_at_marr, 'age': age_at_marr, 'year': marr_year},
                        severity='error' if age_at_marr < 12 else 'warning',
                    ))

            if marr_year and ind.death_year and marr_year > ind.death_year:
                issues.append(Issue(
                    kind='Married after death',
                    node_id=ind.id,
                    name=ind.full_name,
                    description=f'Died {ind.death_year}, married {marr_year}',
                    key='married_after_death', params={'death': ind.death_year, 'year': marr_year},
                    severity='error',
                ))

        for child_id in fam.child_ids:
            child = individuals.get(child_id)
            if not child or not child.birth_year:
                continue
            for parent_id in [fam.husband_id, fam.wife_id]:
                if not parent_id:
                    continue
                parent = individuals.get(parent_id)
                if not parent or not parent.birth_year:
                    continue
                parent_age = child.birth_year - parent.birth_year
                if parent_age < MIN_PARENT_AGE:
                    issues.append(Issue(
                        kind='Parent too young',
                        node_id=parent_id,
                        name=parent.full_name,
                        description=f'Age {parent_age} when {child.full_name} born ({child.birth_year})',
                        key='parent_too_young', params={'n': parent_age, 'age': parent_age,
                                                        'child_id': child_id, 'year': child.birth_year},
                        severity='error',
                    ))
                elif parent_age > MAX_PARENT_AGE:
                    issues.append(Issue(
                        kind='Parent too old',
                        node_id=parent_id,
                        name=parent.full_name,
                        description=f'Age {parent_age} when {child.full_name} born ({child.birth_year})',
                        key='parent_too_old', params={'n': parent_age, 'age': parent_age,
                                                      'child_id': child_id, 'year': child.birth_year},
                        severity='warning',
                    ))

    # Deduplicate: same person + kind + description can appear from both spouse slots
    seen:   set[tuple[str, str, str]] = set()
    unique: list[Issue]               = []
    for iss in issues:
        key = (iss.node_id, iss.kind, iss.description)
        if key not in seen:
            seen.add(key)
            unique.append(iss)

    # Errors first, then warnings; alphabetical within each group
    unique.sort(key=lambda i: (0 if i.severity == 'error' else 1, i.kind, i.name))
    return unique


def issue_texts(issue: Issue, lang: str, names: dict[str, str]) -> tuple[str, str, str]:
    """``(kind, description, person name)`` of *issue* in *lang*.

    *names* maps person id -> display name in that language.  An issue built without a ``key``
    (older callers) keeps its English text.
    """
    from .i18n import t
    name = names.get(issue.node_id, issue.name)
    if not issue.key:
        return issue.kind, issue.description, name
    params = dict(issue.params)
    if 'child_id' in params:
        params['child'] = names.get(params['child_id'], params['child_id'])
    return (t(f'issue.{issue.key}', lang), t(f'issue.{issue.key}.desc', lang, **params), name)
