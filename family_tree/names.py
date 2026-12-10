"""Names in two scripts: how a person is shown in English (Latin) and in Russian (Cyrillic).

Everything here is local: names are never sent to any service.

For each part of a name (given name, surname, maiden name) the Russian form is the first of

1. a per-person entry in the names file (``people`` -> ``@I1@``),
2. a Russian name recorded in the GEDCOM itself (``_RUSNAME``, or a ``TRAN`` record whose
   ``LANG`` is ``ru``),
3. the names file's word lists (``given`` / ``surnames``): one entry fixes everyone who shares
   the name,
4. the same lists' ``auto`` section, which ``family-tree names --write`` fills with drafts,
5. rule-based transliteration, so nothing is ever left blank.

A name that is already Cyrillic stays as written in Russian and is romanised for English.
Transliteration is only a *draft*: it cannot know that John is Джон, which is why the
``names`` command lists what to review.

Names file (``data/names_ru.json`` or ``$NAMES_FILE``)::

    {"people":   {"@I1@": {"given": "Якуб", "surname": "Ковал", "en": {"given": "Jacob"}}},
     "given":    {"Jakub": "Якуб"},
     "surnames": {"Kowal": "Ковал"},
     "auto":     {"given": {}, "surnames": {}}}
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass

from .gedcom_parser import UNKNOWN, Individual

# ── Transliteration ────────────────────────────────────────────────────────

_CYRILLIC = re.compile('[Ѐ-ӿ]')
_WORD = re.compile(r"[^\W\d_]+")

# Longest sequences first.  Polish / German / English spellings are read the Slavic way
# (j = й, w = в): Jakub -> Якуб.  English names (John, Elizabeth) need the word lists.
_LAT_TO_RU = [
    ('shch', 'щ'), ('szcz', 'щ'), ('tsch', 'ч'), ('sch', 'ш'), ('tch', 'ч'),
    ('zh', 'ж'), ('kh', 'х'), ('ch', 'ч'), ('cz', 'ч'), ('sh', 'ш'), ('sz', 'ш'), ('rz', 'ж'),
    ('ts', 'ц'), ('dz', 'дз'), ('th', 'т'), ('ph', 'ф'), ('ck', 'к'), ('ee', 'и'), ('oo', 'у'),
    ('ja', 'я'), ('je', 'е'), ('jo', 'ё'), ('ju', 'ю'), ('ya', 'я'), ('ye', 'е'), ('yo', 'ё'),
    ('yu', 'ю'), ('ci', 'ци'), ('ce', 'це'), ('cy', 'цы'),
    ('a', 'а'), ('b', 'б'), ('c', 'к'), ('d', 'д'), ('e', 'е'), ('f', 'ф'), ('g', 'г'),
    ('h', 'х'), ('i', 'и'), ('j', 'й'), ('k', 'к'), ('l', 'л'), ('m', 'м'), ('n', 'н'),
    ('o', 'о'), ('p', 'п'), ('q', 'к'), ('r', 'р'), ('s', 'с'), ('t', 'т'), ('u', 'у'),
    ('v', 'в'), ('w', 'в'), ('x', 'кс'), ('y', 'и'), ('z', 'з'),
    ('ł', 'л'), ('ż', 'ж'), ('ź', 'з'), ('ś', 'с'), ('ć', 'ч'), ('ń', 'н'), ('ó', 'у'),
    ('ą', 'он'), ('ę', 'ен'), ('ä', 'е'), ('ö', 'ё'), ('ü', 'ю'), ('ß', 'сс'),
]
_RU_TO_LAT = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo', 'ж': 'zh', 'з': 'z',
    'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r',
    'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh',
    'щ': 'shch', 'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}


def fold(text: str) -> str:
    """Search key: case-folded, accents dropped, ``ё`` = ``е``.  Applied to both sides of a match."""
    # NFKD would also split "й" into "и" + a mark and drop the mark, so "й" is set aside first.
    text = unicodedata.normalize('NFKD', (text or '').casefold().replace('й', '\0'))
    return ''.join(c for c in text if not unicodedata.combining(c)).replace('\0', 'й').replace('ё', 'е')


def has_cyrillic(text: str) -> bool:
    return bool(_CYRILLIC.search(text or ''))


def _case_like(source: str, converted: str) -> str:
    """Give *converted* the capitalisation of *source* (Title, UPPER or lower)."""
    if len(source) > 1 and source.isupper():
        return converted.upper()
    if source[:1].isupper():
        return converted[:1].upper() + converted[1:]
    return converted


def _latin_word_to_ru(word: str) -> str:
    low = word.lower()
    out, i = [], 0
    while i < len(low):
        for src, dst in _LAT_TO_RU:
            if low.startswith(src, i):
                # a word-initial "e" is the Russian э (Edward -> Эдвард); elsewhere е
                out.append('э' if (src == 'e' and i == 0) else dst)
                i += len(src)
                break
        else:                                   # unknown letter: drop accents, else keep it
            base = unicodedata.normalize('NFKD', low[i])[0]
            hit = next((d for s, d in _LAT_TO_RU if s == base), None)
            out.append(hit if hit else low[i])
            i += 1
    return _case_like(word, ''.join(out))


def _ru_word_to_latin(word: str) -> str:
    return _case_like(word, ''.join(_RU_TO_LAT.get(ch, ch) for ch in word.lower()))


def _map_words(text: str, fn) -> str:
    return _WORD.sub(lambda m: fn(m.group(0)), text)


def to_russian(text: str) -> str:
    """Latin text as Cyrillic.  Words that are already Cyrillic are left alone."""
    return _map_words(text, lambda w: w if has_cyrillic(w) else _latin_word_to_ru(w))


def to_latin(text: str) -> str:
    """Cyrillic text as Latin.  Words that are already Latin are left alone."""
    return _map_words(text, lambda w: _ru_word_to_latin(w) if has_cyrillic(w) else w)


# ── The names file ─────────────────────────────────────────────────────────

@dataclass
class NameParts:
    given: str
    surname: str
    maiden: str

    @property
    def full(self) -> str:
        return ' '.join(p for p in (self.given, self.surname) if p) or UNKNOWN


def _clean(mapping, name: str) -> dict:
    if mapping is None:
        return {}
    if not isinstance(mapping, dict):
        raise ValueError(f'names file: "{name}" must be an object')
    return mapping


class NameBook:
    """Russian (and optionally corrected Latin) spellings of the names in a tree."""

    def __init__(self, people: dict | None = None, given: dict | None = None,
                 surnames: dict | None = None, auto: dict | None = None):
        self.people = _clean(people, 'people')
        self.given = {k.casefold(): v for k, v in _clean(given, 'given').items()}
        self.surnames = {k.casefold(): v for k, v in _clean(surnames, 'surnames').items()}
        auto = _clean(auto, 'auto')
        self.auto_given = {k.casefold(): v for k, v in _clean(auto.get('given'), 'auto.given').items()}
        self.auto_surnames = {k.casefold(): v
                              for k, v in _clean(auto.get('surnames'), 'auto.surnames').items()}

    @classmethod
    def load(cls, path: str | None) -> NameBook:
        """Read a names file.  ``None`` gives an empty book (transliteration only)."""
        if not path:
            return cls()
        with open(path, encoding='utf-8') as fh:
            try:
                raw = json.load(fh)
            except json.JSONDecodeError as exc:
                raise ValueError(f'{path}: not valid JSON ({exc})') from exc
        if not isinstance(raw, dict):
            raise ValueError(f'{path}: expected a JSON object')
        return cls(raw.get('people'), raw.get('given'), raw.get('surnames'), raw.get('auto'))

    # -- one part of a name -------------------------------------------------
    def _word_ru(self, word: str, table: dict, auto: dict) -> str:
        if has_cyrillic(word):
            return word
        key = word.casefold()
        return table.get(key) or auto.get(key) or _latin_word_to_ru(word)

    def _part_ru(self, text: str, table: dict, auto: dict) -> str:
        """Each word of *text* in Russian; hyphens and spaces are kept (``Mary-Ann``)."""
        return _map_words(text, lambda w: self._word_ru(w, table, auto))

    def parts(self, ind: Individual, lang: str) -> NameParts:
        """The given name, surname and maiden name of *ind* for *lang* ('en' or 'ru').

        A person with no name at all has empty parts (``full`` is then :data:`UNKNOWN`).
        """
        given = '' if ind.given_name == UNKNOWN else ind.given_name
        surname, maiden = ind.surname, ind.maiden_name
        entry = self.people.get(ind.id)
        entry = entry if isinstance(entry, dict) else {}

        if lang == 'ru':
            alt = getattr(ind, 'ru_name', None) or {}
            fields = {'given': given, 'surname': surname, 'maiden': maiden}
            tables = {'given': (self.given, self.auto_given),
                      'surname': (self.surnames, self.auto_surnames),
                      'maiden': (self.surnames, self.auto_surnames)}
            out = {}
            for field, value in fields.items():
                custom = entry.get(field) or alt.get(field)
                if custom:
                    out[field] = str(custom)
                elif not value:
                    out[field] = ''
                else:
                    out[field] = self._part_ru(value, *tables[field])
            return NameParts(out['given'], out['surname'], out['maiden'])

        custom = entry.get('en') if isinstance(entry.get('en'), dict) else {}
        return NameParts(
            str(custom.get('given') or to_latin(given)),
            str(custom.get('surname') or to_latin(surname)),
            str(custom.get('maiden') or to_latin(maiden)))

    def full_name(self, ind: Individual, lang: str) -> str:
        """Display name for *lang*; :data:`UNKNOWN` when the person has none.

        English names that are already Latin come back exactly as the parser stored them.
        """
        entry = self.people.get(ind.id)
        overridden = isinstance(entry, dict) and entry.get('en')
        if lang != 'ru' and not overridden and not has_cyrillic(ind.full_name):
            return ind.full_name or UNKNOWN
        return self.parts(ind, lang).full


# ── The `names` command ────────────────────────────────────────────────────

_UNSURE = re.compile(r'th|w|x|q|j|h|mc|ph|ck|ee|oo|(.)\1|[^\x00-\x7f]', re.I)


def tokens_to_review(individuals: dict[str, Individual], book: NameBook) -> dict[str, dict[str, str]]:
    """Name words the file does not cover yet, with a drafted Russian form for each.

    ``{'given': {'Jakub': 'Якуб'}, 'surnames': {...}}`` -- only words that are Latin and
    absent from every table, so rerunning never proposes something already decided.
    """
    out: dict[str, dict[str, str]] = {'given': {}, 'surnames': {}}
    for ind in individuals.values():
        if ind.id in book.people:
            continue
        for kind, field, text, table, auto in (
                ('given', 'given', '' if ind.given_name == UNKNOWN else ind.given_name,
                 book.given, book.auto_given),
                ('surnames', 'surname', ind.surname, book.surnames, book.auto_surnames),
                ('surnames', 'maiden', ind.maiden_name, book.surnames, book.auto_surnames)):
            if ind.ru_name.get(field):          # the GEDCOM already says how this person's is written
                continue
            for word in re.findall(r"[^\W\d_]+", text or ''):
                key = word.casefold()
                if has_cyrillic(word) or key in table or key in auto:
                    continue
                out[kind].setdefault(word, _latin_word_to_ru(word))
    return out


def is_unsure(word: str) -> bool:
    """Spellings where rule-based transliteration is most likely to need a human."""
    return bool(_UNSURE.search(word)) or (len(word) > 1 and word.isupper())


def write_auto(path: str, proposals: dict[str, dict[str, str]]) -> int:
    """Add *proposals* to the ``auto`` section of the names file (created if missing).

    Existing entries -- including anything a person has edited -- are never overwritten.
    Returns how many words were added.
    """
    raw: dict = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            raw = json.load(fh)
    auto = raw.setdefault('auto', {})
    added = 0
    for kind in ('given', 'surnames'):
        section = auto.setdefault(kind, {})
        have = {k.casefold() for k in section} | {k.casefold() for k in raw.get(kind, {})}
        for word, ru in proposals.get(kind, {}).items():
            if word.casefold() not in have:
                section[word] = ru
                added += 1
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(raw, fh, ensure_ascii=False, indent=2, sort_keys=False)
        fh.write('\n')
    os.replace(tmp, path)
    return added
