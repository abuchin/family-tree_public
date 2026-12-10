"""Per-person event lists for the Timeline and Map views.

Turns the raw ``Event`` records captured by the parser into plain dicts that
can be serialised to JSON.  Family events (marriage, divorce) are attached to
both spouses, duplicates are merged, and events carrying neither a date nor a
place are dropped (they cannot be shown on either view).

Approximate dates are never rewritten: ``date_raw`` keeps the text exactly as
it appears in the GEDCOM file ("ABT 1910"); ``year`` is only used for ordering
and positioning.
"""
from __future__ import annotations
from .gedcom_parser import Event, Family, Individual, parse_date
from .i18n import display_date, norm_lang, t

EVENT_LABELS = {
    'BIRT': 'Born',
    'DEAT': 'Died',
    'BURI': 'Buried',
    'CREM': 'Cremated',
    'RESI': 'Residence',
    'CENS': 'Census',
    'IMMI': 'Immigration',
    'EMIG': 'Emigration',
    'NATU': 'Naturalization',
    'OCCU': 'Occupation',
    'MARR': 'Marriage',
    'DIV':  'Divorce',
    'ENGA': 'Engagement',
    'EVEN': 'Event',
}

_NO_YEAR = 9999


def _event_dict(ev: Event, person_id: str) -> dict:
    d = parse_date(ev.date)
    label = EVENT_LABELS.get(ev.type, ev.type.title())
    if ev.type in ('EVEN', 'OCCU') and ev.note:
        label = ev.note if ev.type == 'EVEN' else f'Occupation: {ev.note}'
    return {
        'person_id':   person_id,
        'family_id':   ev.family_id,
        'type':        ev.type,
        'note':        ev.note,
        'label':       label,
        'date_raw':    d['raw'],
        'year':        d['year'],
        'month':       d['month'],
        'day':         d['day'],
        'precision':   d['precision'],
        'approximate': d['approximate'],
        'place':       ev.place,
        'sort_key':    (d['year'] or _NO_YEAR, d['month'] or 0, d['day'] or 0),
    }


def build_person_events(
    individuals: dict[str, Individual],
    families:    dict[str, Family],
) -> dict[str, list[dict]]:
    """Return ``{person_id: [event dict, ...]}`` sorted chronologically."""
    raw: dict[str, list[dict]] = {pid: [] for pid in individuals}

    for ind in individuals.values():
        for ev in ind.events:
            raw[ind.id].append(_event_dict(ev, ind.id))

    for fam in families.values():
        for spouse_id in (fam.husband_id, fam.wife_id):
            if spouse_id in raw:
                for ev in fam.events:
                    raw[spouse_id].append(_event_dict(ev, spouse_id))

    result: dict[str, list[dict]] = {}
    for pid, events in raw.items():
        merged: list[dict] = []
        for e in events:
            if not e['date_raw'] and not e['place']:
                continue
            match = next((m for m in merged if _same_event(m, e)), None)
            if match is None:
                merged.append(e)
                continue
            # A duplicate: keep whichever copy knows the place / family.
            if not match['place'] and e['place']:
                match['place'] = e['place']
            if e['family_id'] and not match['family_id']:
                match['family_id'] = e['family_id']
        ordered = sorted(merged, key=lambda e: e['sort_key'])
        for i, e in enumerate(ordered):
            e['id'] = f'{pid}:{i}'
        result[pid] = ordered
    return result


def _same_event(a: dict, b: dict) -> bool:
    """True when *b* is a duplicate record of *a* (not merely a similar one).

    The date alone does not identify an event: two undated residences in
    different towns, or undated marriages from different families, are
    distinct.  Events merge only when type, date and (for generic EVENs) label
    match and neither their places nor their families contradict each other.
    """
    if a['type'] != b['type'] or a['date_raw'] != b['date_raw']:
        return False
    if a['type'] == 'EVEN' and a['label'] != b['label']:
        return False
    if a['place'] and b['place'] and a['place'] != b['place']:
        return False
    if a['family_id'] and b['family_id'] and a['family_id'] != b['family_id']:
        return False
    return True


def event_label(ev: dict, lang: str = 'en') -> str:
    """Name of an event in *lang*.  A free-text event or occupation keeps the text as written."""
    note = ev.get('note') or ''
    if ev['type'] == 'EVEN' and note:
        return note
    base = t(f'event.{ev["type"]}', lang)
    if base == f'event.{ev["type"]}':                 # a tag with no catalogue entry
        base = ev['type'].title()
    return f'{base}: {note}' if ev['type'] == 'OCCU' and note else base


def localize_events(events: dict[str, list[dict]], lang: str) -> dict[str, list[dict]]:
    """Copy of *events* with ``label`` and ``date_raw`` worded for *lang* (English: unchanged).

    The underlying data is not touched: only what is displayed (``ABT 1910`` -> ``ок. 1910``).
    """
    if norm_lang(lang) == 'en':
        return events
    return {pid: [{**e, 'label': event_label(e, lang), 'date_raw': display_date(e['date_raw'], lang)}
                  for e in evs]
            for pid, evs in events.items()}
