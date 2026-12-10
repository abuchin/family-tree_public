"""Family relationships (parents, siblings, children, descendants, ...).

Pure functions of the parsed GEDCOM data, used to grow the selection from one
person to their relatives.  Results are ordered by birth year (people with no
birth year last) and then name, and contain only people that exist in the file.
"""
from __future__ import annotations
from .gedcom_parser import Family, Individual


class Relations:
    def __init__(self, individuals: dict[str, Individual], families: dict[str, Family]) -> None:
        self.individuals = individuals
        self.families = families

    # ── helpers ──────────────────────────────────────────────────────────
    def _order(self, ids) -> list[str]:
        seen: dict[str, None] = {}
        for i in ids:
            if i in self.individuals:
                seen.setdefault(i, None)

        def key(pid: str) -> tuple:
            ind = self.individuals[pid]
            return (ind.birth_year is None, ind.birth_year or 0, ind.full_name or '', pid)
        return sorted(seen, key=key)

    def _families_as_child(self, pid: str) -> list[Family]:
        ind = self.individuals.get(pid)
        return [self.families[f] for f in (ind.famc if ind else []) if f in self.families]

    def _families_as_spouse(self, pid: str) -> list[Family]:
        ind = self.individuals.get(pid)
        return [self.families[f] for f in (ind.fams if ind else []) if f in self.families]

    # ── relationships ────────────────────────────────────────────────────
    def parents(self, pid: str) -> list[str]:
        return self._order(p for fam in self._families_as_child(pid)
                           for p in (fam.husband_id, fam.wife_id) if p)

    def children(self, pid: str) -> list[str]:
        return self._order(c for fam in self._families_as_spouse(pid) for c in fam.child_ids)

    def partners(self, pid: str) -> list[str]:
        return self._order(s for fam in self._families_as_spouse(pid)
                           for s in (fam.husband_id, fam.wife_id) if s and s != pid)

    def siblings(self, pid: str, half: bool = True) -> list[str]:
        """Full siblings, plus half-siblings (a shared parent only) when *half*."""
        full = {c for fam in self._families_as_child(pid) for c in fam.child_ids}
        out = set(full)
        if half:
            for parent in self.parents(pid):
                out.update(self.children(parent))
        out.discard(pid)
        return self._order(out)

    def descendants(self, pid: str, limit: int | None = None) -> list[str]:
        """Children, grandchildren, ... (cycle-safe).  At most *limit* people if given."""
        out: dict[str, None] = {}
        queue = [pid]
        while queue:
            nxt = []
            for p in queue:
                for c in self.children(p):
                    if c != pid and c not in out:
                        out[c] = None
                        nxt.append(c)
            queue = nxt
        ordered = self._order(out)
        return ordered[:limit] if limit else ordered

    def ancestors(self, pid: str, limit: int | None = None) -> list[str]:
        out: dict[str, None] = {}
        queue = [pid]
        while queue:
            nxt = []
            for p in queue:
                for a in self.parents(p):
                    if a != pid and a not in out:
                        out[a] = None
                        nxt.append(a)
            queue = nxt
        ordered = self._order(out)
        return ordered[:limit] if limit else ordered
