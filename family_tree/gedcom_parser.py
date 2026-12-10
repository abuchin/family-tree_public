"""GEDCOM 5.5.1 parser.

Handles standard tags plus common MyHeritage extensions:
  _MARNM  — married/maiden name
  _PERSONALPHOTO / _PRIM — primary personal photo in OBJE records
"""
from __future__ import annotations
import os
import re
from dataclasses import dataclass, field

_YEAR_RE = re.compile(r'\b(\d{4})\b')
_QUAL_RE = re.compile(r'^(ABT|BEF|AFT|CAL|EST|CIR|FROM|TO|INT)\s+', re.I)
_BET_RE  = re.compile(r'\s+AND\s+.*$', re.I)


def _extract_year(date_str: str) -> int | None:
    """Extract a four-digit year from a GEDCOM date string, ignoring qualifiers."""
    if not date_str:
        return None
    clean = _QUAL_RE.sub('', date_str.strip())
    clean = _BET_RE.sub('', clean)
    m = _YEAR_RE.search(clean)
    return int(m.group(1)) if m else None


_MONTHS = {m: i + 1 for i, m in enumerate(
    ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'])}
_QUAL_WORD_RE = re.compile(r'^(ABT|BEF|AFT|CAL|EST|CIR|FROM|TO|INT|BET)\b', re.I)
_DMY_RE = re.compile(r'(?:(\d{1,2})\s+)?(?:([A-Za-z]{3})[A-Za-z]*\s+)?(\d{4})')


def parse_date(raw: str) -> dict:
    """Parse a GEDCOM date string without discarding what was written.

    Returns ``year``/``month``/``day`` (``None`` when unknown), ``precision``
    (``'day'``, ``'month'``, ``'year'`` or ``'none'``), ``approximate`` (True when
    a qualifier such as ABT/BEF/AFT/BET is present) and the untouched ``raw`` text.
    """
    raw = (raw or '').strip()
    out = {'raw': raw, 'year': None, 'month': None, 'day': None,
           'precision': 'none', 'approximate': False}
    if not raw:
        return out
    out['approximate'] = bool(_QUAL_WORD_RE.match(raw))
    clean = _BET_RE.sub('', _QUAL_RE.sub('', raw.replace('BET ', '', 1) if raw.upper().startswith('BET ') else raw))
    m = _DMY_RE.search(clean)
    if not m:
        return out
    day, mon, year = m.groups()
    out['year'] = int(year)
    out['precision'] = 'year'
    if mon and mon.upper() in _MONTHS:
        out['month'] = _MONTHS[mon.upper()]
        out['precision'] = 'month'
        if day:
            out['day'] = int(day)
            out['precision'] = 'day'
    return out


@dataclass
class Event:
    """A dated, placed life event (birth, residence, census, marriage, ...)."""
    type: str                       # BIRT, DEAT, BURI, RESI, CENS, IMMI, EMIG, OCCU, MARR, DIV, EVEN:<kind>
    date: str = ''                  # raw GEDCOM date text, kept as written
    place: str = ''                 # raw GEDCOM place text (key into the place lookup)
    note: str = ''                  # e.g. occupation text or EVEN TYPE
    person_id: str | None = None
    family_id: str | None = None


_INDI_EVENT_TAGS = {'BIRT', 'DEAT', 'BURI', 'CREM', 'RESI', 'CENS', 'IMMI', 'EMIG',
                    'NATU', 'OCCU', 'EVEN'}
_FAM_EVENT_TAGS  = {'MARR', 'DIV', 'ENGA'}
_ADDR_PART_TAGS  = ('ADR1', 'ADR2', 'CITY', 'STAE', 'CTRY')


# What a person with no recorded name is called inside the data.  It is an internal marker:
# the interface shows the translated word instead (see ``i18n`` and ``names``).
UNKNOWN = 'Unknown'

_RU_LANGS = {'ru', 'rus', 'russian'}


def _parse_alt_name(raw: str) -> tuple[str, str]:
    """``(given, surname)`` of an alternate-language name.  ``Иван /Петров/`` is read as GEDCOM
    writes it; without slashes (``Иван Петров``) the last word is taken as the surname."""
    raw = raw.strip()
    if '/' in raw:
        given, surname, _full = _parse_name(raw)
        return ('' if given == UNKNOWN else given), surname
    given, _, surname = raw.rpartition(' ')
    return (given, surname) if given else (raw, '')


def _parse_name(raw: str) -> tuple[str, str, str]:
    """Return (given, surname, full_display) from a GEDCOM NAME value.

    GEDCOM surnames are delimited by forward slashes: ``John /Smith/``.
    """
    raw = raw.strip()
    if not raw or raw in ('/', '//'):
        return UNKNOWN, '', UNKNOWN
    m = re.match(r'^(.*?)\s*/([^/]*)/\s*(.*)$', raw)
    if m:
        prefix  = m.group(1).strip()
        surname = m.group(2).strip()
        suffix  = m.group(3).strip()
        given   = ' '.join(filter(None, [prefix, suffix]))
        full    = ' '.join(filter(None, [given, surname]))
        return given or UNKNOWN, surname, full or UNKNOWN
    return raw, '', raw


@dataclass
class Individual:
    id: str
    given_name: str = ''
    surname: str = ''
    full_name: str = ''
    maiden_name: str = ''
    sex: str = 'U'
    birth_date: str = ''
    birth_year: int | None = None
    birth_place: str = ''
    death_date: str = ''
    death_year: int | None = None
    death_place: str = ''
    is_deceased: bool = False
    photo_url: str | None = None
    occupation: str = ''
    fams: list[str] = field(default_factory=list)   # families where this person is a spouse
    famc: list[str] = field(default_factory=list)   # families where this person is a child
    events: list[Event] = field(default_factory=list)
    # Russian spelling recorded in the file itself: {'given', 'surname', 'maiden'} (may be empty)
    ru_name: dict[str, str] = field(default_factory=dict)


@dataclass
class Family:
    id: str
    husband_id: str | None = None
    wife_id: str | None = None
    child_ids: list[str] = field(default_factory=list)
    marr_date: str = ''
    marr_place: str = ''
    is_divorced: bool = False
    events: list[Event] = field(default_factory=list)


def parse_gedcom(filepath: str) -> tuple[dict[str, Individual], dict[str, Family]]:
    """Parse a GEDCOM file and return (individuals, families) dictionaries."""
    if not os.path.isfile(filepath):
        raise FileNotFoundError(
            f'GEDCOM file not found: {os.path.abspath(filepath)}\n'
            'Copy your .ged file there, or point the GED_FILE environment variable '
            'at it (see README, "Setup").')
    with open(filepath, 'rb') as fh:
        raw = fh.read()
    if raw[:3] == b'\xef\xbb\xbf':   # strip UTF-8 BOM
        raw = raw[3:]
    lines = raw.decode('utf-8', errors='replace').splitlines()

    individuals: dict[str, Individual] = {}
    families:    dict[str, Family]     = {}

    current_type: str | None = None
    current_id:   str | None = None

    indi: Individual | None = None
    fam:  Family     | None = None

    ctx1: str = ''   # level-1 tag (e.g. BIRT, NAME, OBJE)
    ctx2: str = ''   # level-2 tag
    cur_event: Event | None = None   # event record currently being filled
    addr_parts: list[str] = []       # level-3 address lines under the current event
    tran_name: tuple[str, str] | None = None   # NAME > TRAN waiting for its LANG

    def close_event() -> None:
        nonlocal cur_event, addr_parts
        if cur_event is not None and not cur_event.place and addr_parts:
            cur_event.place = ', '.join(addr_parts)
        cur_event = None
        addr_parts = []

    # OBJE (photo) accumulator
    in_obje       = False
    obje_file:    str  = ''
    obje_prim:    bool = False
    obje_personal: bool = False

    def flush_obje() -> None:
        nonlocal in_obje, obje_file, obje_prim, obje_personal
        if in_obje and obje_prim and obje_personal and obje_file and indi and not indi.photo_url:
            indi.photo_url = obje_file
        in_obje       = False
        obje_file     = ''
        obje_prim     = False
        obje_personal = False

    def flush_record() -> None:
        nonlocal indi, fam, current_type, current_id
        flush_obje()
        close_event()
        if current_type == 'INDI' and indi:
            individuals[current_id] = indi  # type: ignore[index]
        elif current_type == 'FAM' and fam:
            families[current_id] = fam      # type: ignore[index]
        indi = None
        fam  = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(None, 2)
        if not parts:
            continue
        try:
            level = int(parts[0])
        except ValueError:
            continue
        tag   = parts[1] if len(parts) > 1 else ''
        value = parts[2] if len(parts) > 2 else ''

        if level == 0:
            flush_record()
            ctx1 = ctx2 = ''
            if tag.startswith('@') and len(parts) > 2:
                current_id   = tag
                current_type = parts[2].strip()
                if current_type == 'INDI':
                    indi = Individual(id=current_id)
                elif current_type == 'FAM':
                    fam  = Family(id=current_id)
                else:
                    current_type = None
                    current_id   = None
            else:
                current_type = None
                current_id   = None
            continue

        if current_type == 'INDI' and indi is not None:
            if level == 1:
                if tag == 'OBJE':
                    flush_obje()
                    in_obje = True
                else:
                    if in_obje:
                        flush_obje()
                    ctx2 = ''
                ctx1 = tag

                close_event()
                if tag in _INDI_EVENT_TAGS:
                    cur_event = Event(type=tag, person_id=indi.id,
                                      note=value.strip() if tag == 'OCCU' else '')
                    indi.events.append(cur_event)

                if tag == 'NAME':
                    given, surname, full = _parse_name(value)
                    if not indi.given_name:
                        indi.given_name = given
                    if not indi.surname:
                        indi.surname = surname
                    if not indi.full_name:
                        indi.full_name = full
                elif tag == 'SEX':
                    indi.sex = value.strip().upper() or 'U'
                elif tag == '_MARNM':
                    indi.maiden_name = value.strip()
                elif tag in ('_RUSNAME', '_RUSMARNM'):          # a Russian spelling, kept for display
                    if tag == '_RUSMARNM':
                        indi.ru_name['maiden'] = value.strip().strip('/')
                    else:
                        given, surname = _parse_alt_name(value)
                        indi.ru_name.update(given=given, surname=surname)
                elif tag == 'OCCU':
                    indi.occupation = value.strip()
                elif tag == 'DEAT':
                    indi.is_deceased = True
                elif tag == 'FAMS':
                    if value.strip():
                        indi.fams.append(value.strip())
                elif tag == 'FAMC':
                    if value.strip():
                        indi.famc.append(value.strip())

            elif level == 2:
                ctx2 = tag
                if cur_event is not None:
                    if tag == 'DATE':
                        cur_event.date = value.strip()
                    elif tag == 'PLAC':
                        cur_event.place = value.strip()
                    elif tag == 'TYPE' and cur_event.type == 'EVEN':
                        kind = value.strip().upper()
                        if kind in _INDI_EVENT_TAGS | _FAM_EVENT_TAGS and kind != 'EVEN':
                            cur_event.type = kind
                        else:
                            cur_event.note = value.strip()
                    elif tag == 'ADDR' and value.strip():
                        addr_parts.append(value.strip())
                if ctx1 == 'BIRT':
                    if tag == 'DATE':
                        indi.birth_date = value.strip()
                        indi.birth_year = _extract_year(value)
                    elif tag == 'PLAC':
                        indi.birth_place = value.strip()
                elif ctx1 == 'DEAT':
                    if tag == 'DATE':
                        indi.death_date = value.strip()
                        indi.death_year = _extract_year(value)
                    elif tag == 'PLAC':
                        indi.death_place = value.strip()
                elif ctx1 == 'NAME':
                    # Fix: parentheses required — without them `or indi.given_name == UNKNOWN`
                    # would always trigger when given_name is UNKNOWN, regardless of tag.
                    if tag == 'GIVN' and (not indi.given_name or indi.given_name == UNKNOWN):
                        indi.given_name = value.strip() or UNKNOWN
                    elif tag == 'SURN' and not indi.surname:
                        indi.surname = value.strip()
                    elif tag == 'TRAN':                          # GEDCOM 7 translation; LANG follows
                        tran_name = _parse_alt_name(value)
                elif ctx1 == 'OBJE':
                    if tag == 'FILE':
                        obje_file = value.strip()
                    elif tag == '_PRIM' and value.strip().upper() == 'Y':
                        obje_prim = True
                    elif tag == '_PERSONALPHOTO' and value.strip().upper() == 'Y':
                        obje_personal = True

            elif level == 3:
                if ctx1 == 'NAME' and ctx2 == 'TRAN' and tag == 'LANG' and tran_name is not None:
                    if value.strip().lower() in _RU_LANGS and 'given' not in indi.ru_name:
                        indi.ru_name.update(given=tran_name[0], surname=tran_name[1])
                    tran_name = None
                # Nested address lines (2 ADDR / 3 ADR2 ...) used when PLAC is absent.
                if cur_event is not None and ctx2 == 'ADDR' and tag in _ADDR_PART_TAGS \
                        and value.strip():
                    addr_parts.append(value.strip())

        elif current_type == 'FAM' and fam is not None:
            if level == 1:
                ctx1 = tag
                close_event()
                if tag in _FAM_EVENT_TAGS:
                    cur_event = Event(type=tag, family_id=fam.id)
                    fam.events.append(cur_event)
                if tag == 'HUSB':
                    fam.husband_id = value.strip() or None
                elif tag == 'WIFE':
                    fam.wife_id = value.strip() or None
                elif tag == 'CHIL':
                    if value.strip():
                        fam.child_ids.append(value.strip())
                elif tag == 'DIV':
                    fam.is_divorced = True
            elif level == 2:
                if cur_event is not None:
                    if tag == 'DATE':
                        cur_event.date = value.strip()
                    elif tag == 'PLAC':
                        cur_event.place = value.strip()
                if ctx1 == 'MARR':
                    if tag == 'DATE':
                        fam.marr_date = value.strip()
                    elif tag == 'PLAC':
                        fam.marr_place = value.strip()

    flush_record()
    return individuals, families
