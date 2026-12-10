"""Generation ranking and server-side tree layout.

``compute_generations`` assigns a generation rank to every individual using
Kahn's BFS (longest-path variant) so that no child ever shares a row with a
parent.

``FamilyTreeLayout`` converts those ranks into concrete (x, y) pixel positions
for a classic T-bar family tree:

    Husband ─── ● ─── Wife          (● = invisible family connector node)
                │
        ┌───────┼───────┐
      Child1  Child2  Child3
"""
from __future__ import annotations
from collections import deque
from .gedcom_parser import Family, Individual


def compute_generations(families: dict[str, Family]) -> dict[str, int]:
    """Return ``{individual_id: generation_rank}`` via Kahn's BFS (longest-path).

    Generation 0 is assigned to the oldest known ancestors (roots of the tree).
    Each successive generation increments by 1.  Individuals not connected to
    any family default to generation 0 via ``dict.get(id, 0)`` at call sites.
    """
    child_to_parents:  dict[str, list[str]] = {}
    parent_to_children: dict[str, list[str]] = {}

    for fam in families.values():
        parents = [p for p in [fam.husband_id, fam.wife_id] if p]
        for child_id in fam.child_ids:
            child_to_parents.setdefault(child_id, []).extend(parents)
            for parent_id in parents:
                parent_to_children.setdefault(parent_id, []).append(child_id)

    all_nodes: set[str] = set(child_to_parents) | set(parent_to_children)
    in_degree = {n: len(child_to_parents.get(n, [])) for n in all_nodes}

    queue: deque[str] = deque(n for n in all_nodes if in_degree[n] == 0)
    gen: dict[str, int] = {n: 0 for n in queue}

    while queue:
        node = queue.popleft()
        for child in parent_to_children.get(node, []):
            in_degree[child] -= 1
            gen[child] = max(gen.get(child, 0), gen[node] + 1)
            if in_degree[child] <= 0:
                queue.append(child)

    _align_spouses(families, gen)
    return gen


def _align_spouses(families: dict[str, Family], gen: dict[str, int]) -> None:
    """Put both spouses of every family in the same generation (in place).

    A spouse who married in has no recorded parents, so on its own they would
    default to generation 0 even when their partner is, say, generation 4 — and
    the couple (plus every child below them) would be drawn in the wrong row.
    Each couple takes the deeper of its two generations, and the shift is pushed
    down to children, repeating until nothing changes (capped, in case bad data
    contains an ancestry loop).
    """
    for _ in range(200):
        changed = False
        for fam in families.values():
            spouses = [p for p in (fam.husband_id, fam.wife_id) if p]
            known = [gen[p] for p in spouses if p in gen]
            if not known:
                continue
            row = max(known)
            for p in spouses:
                if gen.get(p, -1) < row:
                    gen[p] = row
                    changed = True
            for child in fam.child_ids:
                if gen.get(child, -1) < row + 1:
                    gen[child] = row + 1
                    changed = True
        if not changed:
            break


class FamilyTreeLayout:
    """Compute preset x/y positions for a traditional T-bar family tree.

    Couples are placed side-by-side at the same y level.  A small invisible
    family connector node sits between them.  Children branch downward from
    that connector, centered under their parents.
    """

    NODE_W      = 130   # horizontal space per person node (including margin)
    COUPLE_GAP  = 24    # gap between husband and wife nodes
    SIBLING_GAP = 18    # minimum gap between adjacent sibling subtrees
    ROOT_GAP    = 60    # extra gap between unrelated root-family subtrees
    ROW_H       = 170   # vertical pixels per generation

    def __init__(
        self,
        individuals: dict[str, Individual],
        families:    dict[str, Family],
        generations: dict[str, int],
    ) -> None:
        self.individuals  = individuals
        self.families     = families
        self.generations  = generations

        # Each individual's primary family (as a spouse/parent) — first listed
        self.ind_primary_fam: dict[str, str] = {}
        for fam_id, fam in families.items():
            if fam.husband_id and fam.husband_id not in self.ind_primary_fam:
                self.ind_primary_fam[fam.husband_id] = fam_id
            if fam.wife_id and fam.wife_id not in self.ind_primary_fam:
                self.ind_primary_fam[fam.wife_id] = fam_id

        self._width_cache: dict[str, float] = {}

    # ------------------------------------------------------------------
    # Width computation (bottom-up)
    # ------------------------------------------------------------------

    def _subtree_width(self, fam_id: str, visited: frozenset = frozenset()) -> float:
        if fam_id in self._width_cache and not visited:
            return self._width_cache[fam_id]
        if fam_id in visited:
            return 2 * self.NODE_W + self.COUPLE_GAP

        visited   = visited | {fam_id}
        fam       = self.families[fam_id]
        couple_w  = 2 * self.NODE_W + self.COUPLE_GAP

        child_widths = []
        for child_id in fam.child_ids:
            cfam = self.ind_primary_fam.get(child_id)
            if cfam and cfam not in visited:
                child_widths.append(self._subtree_width(cfam, visited))
            else:
                child_widths.append(self.NODE_W)

        if not child_widths:
            result = couple_w
        else:
            children_total = sum(child_widths) + (len(child_widths) - 1) * self.SIBLING_GAP
            result = max(couple_w, children_total)

        if not visited - {fam_id}:   # only cache top-level calls
            self._width_cache[fam_id] = result
        return result

    # ------------------------------------------------------------------
    # Position assignment (top-down)
    # ------------------------------------------------------------------

    def _place_family(
        self,
        fam_id:      str,
        center_x:    float,
        positions:   dict,
        placed_fams: set,
        placed_inds: set,
        visited:     frozenset = frozenset(),
    ) -> None:
        if fam_id in placed_fams or fam_id in visited:
            return

        visited = visited | {fam_id}
        placed_fams.add(fam_id)

        fam    = self.families[fam_id]
        ref_id = fam.husband_id or fam.wife_id
        gen    = self.generations.get(ref_id, 0) if ref_id else 0
        y      = gen * self.ROW_H
        half   = self.COUPLE_GAP / 2 + self.NODE_W / 2

        if fam.husband_id and fam.husband_id not in placed_inds:
            positions[fam.husband_id] = {'x': round(center_x - half), 'y': y}
            placed_inds.add(fam.husband_id)

        if fam.wife_id and fam.wife_id not in placed_inds:
            positions[fam.wife_id] = {'x': round(center_x + half), 'y': y}
            placed_inds.add(fam.wife_id)

        positions[f'fam_{fam_id}'] = {'x': round(center_x), 'y': y}

        if not fam.child_ids:
            return

        child_specs: list[tuple[str, str | None, float]] = []
        for child_id in fam.child_ids:
            cfam = self.ind_primary_fam.get(child_id)
            if cfam and cfam not in visited and cfam not in placed_fams:
                w = self._subtree_width(cfam, visited)
                child_specs.append((child_id, cfam, w))
            else:
                child_specs.append((child_id, None, self.NODE_W))

        total_w = sum(w for _, _, w in child_specs) + (len(child_specs) - 1) * self.SIBLING_GAP
        x = center_x - total_w / 2

        for child_id, cfam, w in child_specs:
            child_center = x + w / 2
            child_gen    = self.generations.get(child_id, gen + 1)
            child_y      = child_gen * self.ROW_H

            if cfam:
                self._place_family(cfam, child_center, positions, placed_fams, placed_inds, visited)
            elif child_id not in placed_inds:
                positions[child_id] = {'x': round(child_center), 'y': child_y}
                placed_inds.add(child_id)

            x += w + self.SIBLING_GAP

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def compute(self) -> dict[str, dict]:
        """Return ``{node_id → {'x': int, 'y': int}}`` for all nodes."""
        positions:   dict[str, dict] = {}
        placed_fams: set[str]        = set()
        placed_inds: set[str]        = set()

        def is_root(fam_id: str) -> bool:
            """True when neither spouse has a known parent family in this dataset."""
            fam = self.families[fam_id]
            for sid in [fam.husband_id, fam.wife_id]:
                if not sid:
                    continue
                ind = self.individuals.get(sid)
                if ind and any(f in self.families for f in ind.famc):
                    return False
            return True

        root_fams = sorted(
            [fid for fid in self.families if is_root(fid)],
            key=lambda fid: self.generations.get(
                self.families[fid].husband_id or self.families[fid].wife_id or '', 0
            ),
        )

        root_widths = [self._subtree_width(rf) for rf in root_fams]
        gap     = self.ROOT_GAP
        total_w = sum(root_widths) + (len(root_fams) - 1) * gap

        x = -total_w / 2
        for rf, rw in zip(root_fams, root_widths, strict=True):
            self._place_family(rf, x + rw / 2, positions, placed_fams, placed_inds)
            x += rw + gap

        # Individuals not reached by any family subtree (isolated / secondary spouses)
        unplaced = [iid for iid in self.individuals if iid not in placed_inds]
        if unplaced:
            margin = total_w / 2 + 400
            by_gen: dict[int, list[str]] = {}
            for iid in unplaced:
                by_gen.setdefault(self.generations.get(iid, 0), []).append(iid)
            for g, ids in sorted(by_gen.items()):
                for i, iid in enumerate(sorted(ids)):
                    positions[iid] = {
                        'x': round(margin + i * (self.NODE_W + 20)),
                        'y': g * self.ROW_H,
                    }

        # Family connector nodes not yet placed (secondary marriages): put them
        # midway between their spouses.
        for fam_id, fam in self.families.items():
            fam_node_id = f'fam_{fam_id}'
            if fam_node_id in positions:
                continue
            spouse_pos = [
                positions[sid]
                for sid in [fam.husband_id, fam.wife_id]
                if sid and sid in positions
            ]
            if spouse_pos:
                avg_x = sum(p['x'] for p in spouse_pos) / len(spouse_pos)
                avg_y = sum(p['y'] for p in spouse_pos) / len(spouse_pos)
                positions[fam_node_id] = {'x': round(avg_x), 'y': round(avg_y)}

        return positions
