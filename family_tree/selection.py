"""The shared selection: what the Tree, Timeline and Map are currently showing.

Everything the user can do to the selection is an *action* handled by the pure
function :func:`reduce`, so the behaviour is testable without Dash.  The Dash
callback in ``callbacks.py`` only translates UI events into actions.

Selection state (stored in a ``dcc.Store``)::

    people           ids shown individually (Timeline rows, Map routes)
    focus            the person whose profile is open (or None)
    filter_place     place chosen on the map; filters the timeline
    highlight_place  place picked on the timeline; ringed on the map
    family_mode      show every family member's migration
    branches         [{'id', 'label', 'people', 'focus', 'relation', 'n'}] groups compared side by side
                     (``label`` is the English text; see :func:`branch_label` for other languages)
    years            [lo, hi] year range, or None for all years
    note             a short message for the user (e.g. "showing the first 60"), in English,
                     with ``note_key`` / ``note_params`` to word it in any language (:func:`note_text`)

Modes are mutually exclusive: individual people, whole family, or compare
branches.  The year range is a view setting and survives changes of selection;
branches also survive picking a person, so a second branch can be started from them.
"""
from __future__ import annotations

from .config import PERSON_COLORS
from .i18n import t
from .relations import Relations

MAX_PEOPLE = 60
MAX_BRANCHES = 6
ADD_RELATIONS = ('parents', 'siblings', 'children', 'descendants')
BRANCH_RELATIONS = ('descendants', 'ancestors')

EMPTY_SELECTION: dict = {
    'people': [], 'focus': None, 'filter_place': None, 'highlight_place': None,
    'family_mode': False, 'branches': [], 'years': None, 'note': '',
    'note_key': '', 'note_params': {},
}


def fresh(**overrides) -> dict:
    sel = {k: (list(v) if isinstance(v, list) else v) for k, v in EMPTY_SELECTION.items()}
    sel.update(overrides)
    return sel


def normalise(sel: dict | None) -> dict:
    """Fill in any keys missing from a stored selection (older browser sessions)."""
    out = fresh()
    out.update(sel or {})
    return out


def _cap(ids: list[str], keep: str | None) -> tuple[list[str], dict | None]:
    """Limit *ids* to ``MAX_PEOPLE``; the second value is the note to show (or ``None``)."""
    if len(ids) <= MAX_PEOPLE:
        return ids, None
    capped = ids[:MAX_PEOPLE]
    if keep and keep not in capped:
        capped[-1] = keep
    return capped, {'key': 'note.capped', 'max': MAX_PEOPLE, 'total': len(ids), 'n': len(ids)}


def _set_note(sel: dict, note: dict | None) -> None:
    """Store a note as English text plus the key and values to word it in any language."""
    if not note:
        sel['note'], sel['note_key'], sel['note_params'] = '', '', {}
        return
    params = {k: v for k, v in note.items() if k != 'key'}
    sel['note'], sel['note_key'], sel['note_params'] = t(note['key'], 'en', **params), note['key'], params


def note_text(sel: dict, lang: str) -> str:
    """The selection's note in *lang* ('' if none).  Older stored selections keep their text."""
    if sel.get('note_key'):
        return t(sel['note_key'], lang, **(sel.get('note_params') or {}))
    return sel.get('note', '')


def branch_label(branch: dict, names: dict[str, str], lang: str) -> str:
    """Label of a compared branch in *lang*: ``Jakub Kowal's descendants`` / ``Потомки: Якуб Ковал``.

    Branches stored before the language switch existed have no ``focus`` and keep their text.
    """
    if not branch.get('focus') or not branch.get('relation'):
        return branch['label']
    label = t(f'branch.{branch["relation"]}', lang, name=names.get(branch['focus'], branch['focus']))
    return f'{label} ({branch["n"]})' if branch.get('n', 1) > 1 else label


def reduce(sel: dict | None, action: dict, rel: Relations, names: dict[str, str]) -> dict | None:
    """Apply *action* to *sel*.  Returns the new selection, or ``None`` for "no change"."""
    sel = normalise(sel)
    kind = action.get('type')
    _set_note(sel, None)

    if kind == 'select':                       # clicked a person in the tree / search
        pid = action['pid']
        # The year range is a view setting, and branches under comparison are kept so the
        # user can pick another person and start a second branch from them.
        return fresh(people=[pid], focus=pid, years=sel['years'], branches=sel['branches'])

    if kind == 'focus':                        # clicked a name in the selection list
        if action['pid'] not in sel['people']:
            return None
        sel['focus'] = action['pid']
        return sel

    if kind == 'timeline_click':
        if not action.get('pid'):
            return None
        sel['focus'] = action['pid']
        sel['highlight_place'] = action.get('place') or None
        return sel

    if kind == 'map_click':
        place = action.get('place')
        if not place:
            return None
        sel['filter_place'] = None if sel['filter_place'] == place else place
        sel['highlight_place'] = None
        return sel

    if kind == 'clear_filter':
        sel['filter_place'] = sel['highlight_place'] = None
        return sel

    if kind == 'reset':
        return fresh()

    if kind == 'family_toggle':
        sel['family_mode'] = not sel['family_mode']
        sel['filter_place'] = sel['highlight_place'] = None
        if sel['family_mode']:
            sel['branches'] = []
        return sel

    if kind == 'years':
        years = action.get('years')
        sel['years'] = [int(years[0]), int(years[1])] if years else None
        return sel

    focus = sel['focus']

    if kind == 'add':                          # add the focus person's relatives
        if not focus or action.get('relation') not in ADD_RELATIONS:
            return None
        found = getattr(rel, action['relation'])(focus)
        people, note = _cap(list(dict.fromkeys(sel['people'] + [focus] + found)), focus)
        sel.update(people=people, branches=[], family_mode=False)
        _set_note(sel, note)
        return sel

    if kind == 'only':
        if not focus:
            return None
        sel['people'] = [focus]
        return sel

    if kind == 'remove':
        pid = action['pid']
        if pid not in sel['people']:
            return None
        sel['people'] = [p for p in sel['people'] if p != pid]
        if sel['focus'] == pid:
            sel['focus'] = sel['people'][0] if sel['people'] else None
        return sel

    if kind == 'branch_new':                   # a branch = the focus person + their descendants/ancestors
        relation = action.get('relation')
        if not focus or relation not in BRANCH_RELATIONS:
            return None
        if len(sel['branches']) >= MAX_BRANCHES:
            _set_note(sel, {'key': 'note.max_branches', 'max': MAX_BRANCHES})
            return sel
        members, note = _cap([focus] + getattr(rel, relation)(focus), focus)
        base = f"{names.get(focus, focus)}'s {relation}"
        taken = {b['label'] for b in sel['branches']}
        label, n, number = base, 2, 1
        while label in taken:
            label, number, n = f'{base} ({n})', n, n + 1
        used = {int(b['id'][1:]) for b in sel['branches']}
        new_id = f'b{next(i for i in range(1, 100) if i not in used)}'
        sel['branches'] = sel['branches'] + [{'id': new_id, 'label': label, 'people': members,
                                              'focus': focus, 'relation': relation, 'n': number}]
        sel.update(family_mode=False, filter_place=None, highlight_place=None)
        _set_note(sel, note)
        return sel

    if kind == 'branch_remove':
        before = len(sel['branches'])
        sel['branches'] = [b for b in sel['branches'] if b['id'] != action.get('id')]
        return sel if len(sel['branches']) != before else None

    if kind == 'branches_clear':
        if not sel['branches']:
            return None
        sel['branches'] = []
        return sel

    return None


def colors_for(sel: dict | None) -> dict[str, str]:
    """One colour per person: by branch when comparing, else by position in the selection."""
    sel = normalise(sel)
    out: dict[str, str] = {}
    if sel['branches']:
        for i, branch in enumerate(sel['branches']):
            for pid in branch['people']:
                out.setdefault(pid, PERSON_COLORS[i % len(PERSON_COLORS)])
        return out
    for i, pid in enumerate(sel['people']):
        out[pid] = PERSON_COLORS[i % len(PERSON_COLORS)]
    return out


def branch_color(index: int) -> str:
    return PERSON_COLORS[index % len(PERSON_COLORS)]
