"""Convert parsed GEDCOM data into Cytoscape.js element descriptors.

Graph model
-----------
The tree uses invisible *family connector nodes* (``fam_*``) rather than
direct person-to-person edges.  This enables clean T-bar layout and distinct
styling for spousal vs. parent-child relationships:

    Husband ──spousal──► fam_@Fxxx@ ──parent-child──► Child
    Wife    ──spousal──►      ▲
"""
from __future__ import annotations
from .gedcom_parser import UNKNOWN, Individual, Family
from .i18n import t
from .names import NameBook


def lifespan_text(birth_year: int | None, death_year: int | None, lang: str = 'en') -> str:
    """``1880 – 1951``, ``b. 1880`` / ``d. 1951`` (``р.`` / ``ум.`` in Russian), or ``?``."""
    if birth_year and death_year:
        return f'{birth_year} – {death_year}'
    if birth_year:
        return t('lifespan.born', lang, year=birth_year)
    if death_year:
        return t('lifespan.died', lang, year=death_year)
    return '?'


def _lifespan(ind: Individual, lang: str = 'en') -> str:
    return lifespan_text(ind.birth_year, ind.death_year, lang)


def _node_label(ind: Individual, lang: str = 'en', book: NameBook | None = None) -> str:
    """Label: given name, surname, then lifespan (each on its own line)."""
    parts = (book or NameBook()).parts(ind, lang)
    lines = [p for p in (parts.given, parts.surname) if p]
    name = '\n'.join(lines) if lines else t('unknown', lang)
    life = _lifespan(ind, lang)
    return name if life == '?' else f'{name}\n{life}'


def _node_classes(ind: Individual) -> str:
    classes = []
    if ind.sex == 'M':
        classes.append('male')
    elif ind.sex == 'F':
        classes.append('female')
    else:
        classes.append('unknown-sex')
    classes.append('deceased' if ind.is_deceased else 'living')
    if not ind.full_name or ind.full_name == UNKNOWN:
        classes.append('no-data')
    return ' '.join(classes)


def build_elements(
    individuals: dict[str, Individual],
    families:    dict[str, Family],
    generations: dict[str, int],
    positions:   dict[str, dict] | None = None,
    names:       NameBook | None = None,
) -> list[dict]:
    """Return a list of Cytoscape element dicts (nodes + edges).

    Every person carries both languages (``label_en`` / ``label_ru``, ``full_name_ru`` ...);
    ``label`` and ``full_name`` are the English ones.  The browser swaps the visible label,
    so changing language never rebuilds the graph.  *names* supplies Russian spellings.
    """
    elements: list[dict] = []
    names = names or NameBook()

    # ── Person nodes ──────────────────────────────────────────────────────
    for ind in individuals.values():
        gen        = generations.get(ind.id, 0)
        birth_info = ind.birth_date or ''
        if ind.birth_place:
            birth_info = f'{birth_info} {ind.birth_place}'.strip()
        death_info = ind.death_date or ''
        if ind.death_place:
            death_info = f'{death_info} {ind.death_place}'.strip()

        en = names.parts(ind, 'en')              # romanised if the file is written in Cyrillic
        display_name = names.full_name(ind, 'en') or UNKNOWN
        if en.maiden and en.maiden != en.surname:
            display_name_with_maiden = f'{display_name} (née {en.maiden})'
        else:
            display_name_with_maiden = display_name

        ru = names.parts(ind, 'ru')
        ru_name = ru.full if ru.full != UNKNOWN else t('unknown', 'ru')
        if ru.maiden and ru.maiden != ru.surname:
            ru_name = f'{ru_name} ({t("maiden.short", "ru")} {ru.maiden})'

        node: dict = {
            'data': {
                'id':           ind.id,
                'label':        _node_label(ind, 'en', names),
                'label_en':     _node_label(ind, 'en', names),
                'label_ru':     _node_label(ind, 'ru', names),
                'full_name':    display_name_with_maiden,
                'full_name_ru': ru_name,
                'maiden_name_ru': ru.maiden,
                'given_name':   ind.given_name,
                'surname':      ind.surname,
                'maiden_name':  en.maiden,
                'sex':          ind.sex,
                'birth_year':   ind.birth_year,
                'death_year':   ind.death_year,
                'lifespan':     _lifespan(ind),
                'birth_date':   ind.birth_date,
                'birth_place':  ind.birth_place,
                'death_date':   ind.death_date,
                'death_place':  ind.death_place,
                'birth_info':   birth_info,
                'death_info':   death_info,
                'is_deceased':  ind.is_deceased,
                'photo_url':    ind.photo_url or '',
                'occupation':   ind.occupation,
                'generation':   gen,
            },
            'classes': _node_classes(ind),
        }
        if positions and ind.id in positions:
            node['position'] = positions[ind.id]
        elements.append(node)

    # ── Family connector nodes + edges ────────────────────────────────────
    # Exports from other tools often reference people who are not in the file
    # (HUSB/WIFE/CHIL pointing at a missing record) or list a child twice.
    # Cytoscape throws on an edge with a missing endpoint or a duplicate id and
    # the whole graph goes blank, so such edges are skipped.
    seen_edges: set[str] = set()
    for fam in families.values():
        fam_node_id = f'fam_{fam.id}'
        marr_info   = fam.marr_date or ''
        if fam.marr_place:
            marr_info = f'{marr_info} {fam.marr_place}'.strip()

        fam_node: dict = {
            'data': {
                'id':          fam_node_id,
                'label':       '',
                'edge_type':   'family',
                'family_id':   fam.id,
                'marr_date':   fam.marr_date  or '',
                'marr_place':  fam.marr_place or '',
                'marr_info':   marr_info,
                'is_divorced': fam.is_divorced,
            },
            'classes': 'fam-node' + (' divorced' if fam.is_divorced else ''),
        }
        if positions and fam_node_id in positions:
            fam_node['position'] = positions[fam_node_id]
        elements.append(fam_node)

        # Spouse → family connector edges
        for spouse_id in [fam.husband_id, fam.wife_id]:
            if not spouse_id or spouse_id not in individuals:
                continue
            edge_id = f'sp_{spouse_id}_{fam.id}'
            if edge_id in seen_edges:
                continue
            seen_edges.add(edge_id)
            elements.append({
                'data': {
                    'id':          f'sp_{spouse_id}_{fam.id}',
                    'source':      spouse_id,
                    'target':      fam_node_id,
                    'edge_type':   'spousal',
                    'family_id':   fam.id,
                    'marr_date':   fam.marr_date  or '',
                    'marr_place':  fam.marr_place or '',
                    'marr_info':   marr_info,
                    'is_divorced': fam.is_divorced,
                },
                'classes': 'spousal' + (' divorced' if fam.is_divorced else ''),
            })

        # Family connector → child edges
        for child_id in fam.child_ids:
            edge_id = f'fc_{fam.id}_{child_id}'
            if child_id not in individuals or edge_id in seen_edges:
                continue
            seen_edges.add(edge_id)
            elements.append({
                'data': {
                    'id':        f'fc_{fam.id}_{child_id}',
                    'source':    fam_node_id,
                    'target':    child_id,
                    'edge_type': 'parent_child',
                    'family_id': fam.id,
                },
                'classes': 'parent-child',
            })

    return elements
