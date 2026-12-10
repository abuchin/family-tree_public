"""Place lookup: original GEDCOM place string -> coordinates.

The lookup is a JSON file (default ``data/places.json``) keyed by the place
text exactly as written in the GEDCOM file::

    {
      "Тула": {"lat": 54.19, "lon": 37.62, "label": "Tula, Russia",
               "precision": "full", "source": "nominatim"}
    }

Correct an ambiguous place once, by editing its entry (set ``"source":
"manual"`` so a later geocoding run never overwrites it); every relative
recorded there picks the change up.

Command line::

    family-tree places data/tree.ged            # report unresolved places
    family-tree places data/tree.ged --geocode  # geocode unresolved places

Privacy: only place text is sent to the geocoder (OpenStreetMap Nominatim) —
never names, dates or any other GEDCOM field.  Leading components that look
like street addresses (contain a digit) are removed before sending.
"""
from __future__ import annotations
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from typing import Callable

DEFAULT_PLACES_FILE = os.path.join(os.path.dirname(__file__), '..', 'data', 'places.json')


def places_path() -> str:
    """Location of the place lookup: ``$PLACES_FILE`` if set, else ``data/places.json``.

    Resolved on every call (not at import) so the file can be switched per run
    or per test.
    """
    return os.environ.get('PLACES_FILE') or DEFAULT_PLACES_FILE

NOMINATIM_URL = 'https://nominatim.openstreetmap.org/search'
DEFAULT_USER_AGENT = 'family-tree-visualizer/0.1'


def user_agent() -> str:
    """Identity sent to Nominatim: ``$GEOCODER_USER_AGENT`` or a generic default.

    Nominatim's usage policy asks every client to identify itself, ideally with a
    way to reach the operator, e.g. ``my-family-tree/1.0 (me@example.com)``.  The
    default is deliberately generic so nothing about you is sent unless you set it.
    """
    return (os.environ.get('GEOCODER_USER_AGENT') or '').strip() or DEFAULT_USER_AGENT
MIN_INTERVAL = 1.1          # Nominatim usage policy: at most 1 request / second

Fetch = Callable[[str], list]


def load_places(path: str | None = None) -> dict[str, dict]:
    path = path or places_path()
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def save_places(places: dict[str, dict], path: str | None = None) -> None:
    path = path or places_path()
    tmp = f'{path}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(places, fh, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp, path)


def collect_place_names(individuals: dict, families: dict) -> list[str]:
    """Every distinct non-empty place string used by any event."""
    names: set[str] = set()
    for obj in [*individuals.values(), *families.values()]:
        for ev in obj.events:
            if ev.place:
                names.add(ev.place)
    return sorted(names)


_NOT_A_PLACE = re.compile(
    r'\b(married|marriage|wife|husband|daughter|son of|father|mother|when|while|'
    r'born|died|baby|weeks?|wks?|moved|lived|came|soc\.? ?sec|ssn|unknown|possibly|'
    r'according|probably|name|aka|nee|née)\b|[?=;@]', re.I)


def clean_place(place: str) -> str:
    """Undo HTML escaping and strip stray angle brackets from a GEDCOM place."""
    place = html.unescape(html.unescape(place))
    return re.sub(r'[<>]', '', place).strip()


def is_geocodable(place: str) -> bool:
    """False for free-text notes that merely live in a PLAC field.

    Such text can contain personal names or other private details, so it is
    never sent to the geocoder; correct it by hand in the lookup instead.
    """
    place = clean_place(place)
    if not place or _NOT_A_PLACE.search(place):
        return False
    if any(len(p.split()) > 6 for p in place.split(',')):
        return False
    return bool(candidate_queries(place))


_STREET_WORDS = {
    'st', 'street', 'rd', 'road', 'ave', 'avenue', 'ln', 'lane', 'dr', 'drive', 'blvd',
    'boulevard', 'pl', 'place', 'ct', 'court', 'apt', 'apartment', 'unit', 'suite', 'ste',
    'box', 'cir', 'circle', 'way', 'hwy', 'terrace', 'ter', 'sq', 'square', 'bldg',
    'building', 'floor', 'fl', 'lot',
}
_ADMIN_WORDS = {'district', 'districts', 'ward', 'precinct', 'assembly', 'block'}


def _street_like(words: list[str]) -> bool:
    return any(w.strip('.').lower() in _STREET_WORDS for w in words)


def _public_part(part: str) -> str:
    """The shareable form of one comma-separated component, or ``''`` to drop it.

    Anything that looks like a street address is dropped *wherever it appears*:
    components containing digits ("12 Main St", "Apt 12", "18"), and named
    streets ending in a street word ("Marlow Terrace").  A trailing postal
    code on an otherwise ordinary name is merely stripped ("Illinois 62704-1234"
    -> "Illinois", "NY 11229" -> "NY").
    """
    words = part.split()
    if not words:
        return ''
    if not re.search(r'\d', part):
        # "Main St" / "Marlow Terrace": a multi-word name ending in a street word
        if len(words) >= 2 and words[-1].strip('.').lower() in _STREET_WORDS:
            return ''
        return part
    *rest, last = words
    if (rest and re.search(r'\d', last) and not any(re.search(r'\d', w) for w in rest)
            and not _street_like(rest) and len(' '.join(rest)) >= 2
            and all(len(w) >= 2 for w in rest)
            and not any(w.lower() in _ADMIN_WORDS for w in rest)):
        return ' '.join(rest)
    return ''


def candidate_queries(place: str) -> list[str]:
    """Queries to try, most specific first.

    Street-address components are removed from *every* position before any
    query is built (see ``_public_part``), so they can never reach the geocoder.
    Progressively shorter suffixes follow: ``"A, B, C"`` -> ``"B, C"`` -> ``"C"``.
    """
    place = re.sub(r'\([^)]*\)', '', clean_place(place))          # drop "(Districts 0001-0250)" notes
    parts = [re.sub(r'\s+', ' ', p).strip() for p in place.split(',') if p.strip()]
    parts = [q for q in (_public_part(p) for p in parts) if q]
    return [', '.join(parts[i:]) for i in range(len(parts))]


def _nominatim_fetch(query: str) -> list:
    params = urllib.parse.urlencode(
        {'q': query, 'format': 'jsonv2', 'limit': 1, 'accept-language': 'en'})
    req = urllib.request.Request(f'{NOMINATIM_URL}?{params}',
                                 headers={'User-Agent': user_agent()})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def geocode_place(place: str, fetch: Fetch = _nominatim_fetch,
                  sleep: Callable[[float], None] = time.sleep) -> dict | None:
    """Geocode one place string; ``None`` when nothing matches."""
    queries = candidate_queries(place) if is_geocodable(place) else []
    for i, q in enumerate(queries):
        try:
            results = fetch(q)
        finally:
            sleep(MIN_INTERVAL)      # also after a failure (e.g. HTTP 429): keep the 1 req/s spacing
        if results:
            hit = results[0]
            return {
                'lat':       round(float(hit['lat']), 5),
                'lon':       round(float(hit['lon']), 5),
                'label':     hit.get('display_name', q),
                'precision': 'full' if i == 0 else 'partial',
                'query':     q,
                'source':    'nominatim',
            }
    return None


def geocode_missing(names: list[str], places: dict[str, dict],
                    path: str | None = None, fetch: Fetch = _nominatim_fetch,
                    sleep: Callable[[float], None] = time.sleep,
                    limit: int | None = None) -> dict[str, dict]:
    """Geocode names not yet in *places* (manual entries are never touched).

    Progress is saved after every lookup, so an interrupted run resumes.
    Places that fail are stored as ``"unresolved"`` (nothing matched) or
    ``"skipped"`` (free text / no geographic part; never sent) so they show up
    in the report and are not retried until the entry is removed.
    """
    todo = [n for n in names if n not in places]
    if limit is not None:
        todo = todo[:limit]
    for n, name in enumerate(todo, 1):
        try:
            hit = geocode_place(name, fetch, sleep)
        except Exception as exc:                  # network hiccup: leave for next run
            print(f'  [{n}/{len(todo)}] error for {name!r}: {exc}')
            continue
        places[name] = hit or {'source': 'unresolved' if is_geocodable(name) else 'skipped'}
        print(f'  [{n}/{len(todo)}] {name!r} -> '
              f'{places[name].get("label", "UNRESOLVED")}')
        if path:
            save_places(places, path)
    return places


def resolved(places: dict[str, dict]) -> dict[str, dict]:
    """Only entries that have coordinates."""
    return {k: v for k, v in places.items() if 'lat' in v and 'lon' in v}


def run_cli(gedcom: str, places_file: str | None = None, geocode: bool = False,
            limit: int | None = None, agent: str | None = None) -> int:
    """Report which places still need coordinates and, with *geocode*, look them up.

    Backs the ``family-tree places`` command.  Only place names are ever sent to the geocoder.
    """
    from .gedcom_parser import parse_gedcom

    if agent:
        os.environ['GEOCODER_USER_AGENT'] = agent
    inds, fams = parse_gedcom(gedcom)
    names  = collect_place_names(inds, fams)
    path   = places_file or places_path()
    places = load_places(path)
    missing = [n for n in names if n not in places]
    bad = [n for n in names if places.get(n, {}).get('source') in ('unresolved', 'skipped')]
    print(f'{len(names)} distinct places: {len(names) - len(missing) - len(bad)} resolved, '
          f'{len(missing)} not yet looked up, {len(bad)} unresolved')
    if geocode and missing:
        if user_agent() == DEFAULT_USER_AGENT:
            print('Note: Nominatim asks clients to identify themselves. Using the generic '
                  f'identity {DEFAULT_USER_AGENT!r}; to add your own contact, set '
                  'GEOCODER_USER_AGENT or pass --user-agent. Only place names are sent.')
        geocode_missing(names, places, path, limit=limit)
    elif bad:
        print(f'Unresolved (edit {path} to add coordinates):')
        for n in bad:
            print('  ', n)
    return 0
