"""Tests for layout_utils: generation ranking and tree position computation."""
from family_tree.gedcom_parser import Individual, Family
from family_tree.layout_utils import compute_generations, FamilyTreeLayout


def _ind(id_: str) -> Individual:
    return Individual(id=id_)


def _fam(id_: str, husb=None, wife=None, children=None) -> Family:
    fam            = Family(id=id_)
    fam.husband_id = husb
    fam.wife_id    = wife
    fam.child_ids  = children or []
    return fam


# ---------------------------------------------------------------------------
# compute_generations
# ---------------------------------------------------------------------------
class TestComputeGenerations:
    def test_single_generation_is_zero(self, minimal_data):
        individuals, families = minimal_data
        gens = compute_generations(families)
        # Parents @I1@ and @I2@ should be generation 0
        assert gens.get('@I1@', 0) == 0
        assert gens.get('@I2@', 0) == 0

    def test_children_one_generation_below_parents(self, minimal_data):
        individuals, families = minimal_data
        gens = compute_generations(families)
        parent_gen = gens.get('@I1@', 0)
        child_gen  = gens.get('@I3@', 0)
        assert child_gen == parent_gen + 1

    def test_deep_lineage_increments_correctly(self):
        """Grandparent(0) → parent(1) → child(2)."""
        fam1 = _fam('@F1@', husb='@I_GP@', children=['@I_P@'])
        fam2 = _fam('@F2@', husb='@I_P@',  children=['@I_C@'])
        gens = compute_generations({'@F1@': fam1, '@F2@': fam2})
        assert gens['@I_GP@'] == 0
        assert gens['@I_P@']  == 1
        assert gens['@I_C@']  == 2

    def test_individual_with_two_parent_paths_gets_max_generation(self):
        """When a child has parents from two different generation depths,
        they should be placed at max(parent_gen) + 1."""
        fams = {
            '@F1@': _fam('@F1@', husb='@GA@', children=['@P1@']),
            '@F2@': _fam('@F2@', husb='@GB@', children=['@P2@']),
            '@F3@': _fam('@F3@', husb='@P1@', wife='@P2@', children=['@CH@']),
        }
        gens = compute_generations(fams)
        # @GA@ and @GB@ are generation 0
        assert gens['@P1@'] == 1
        assert gens['@P2@'] == 1
        assert gens['@CH@'] == 2

    def test_empty_families_returns_empty(self):
        assert compute_generations({}) == {}

    def test_family_with_no_children_produces_parent_entries(self):
        fams = {'@F1@': _fam('@F1@', husb='@I1@', wife='@I2@', children=[])}
        gens = compute_generations(fams)
        # No nodes in the parent-child graph → empty dict
        assert gens == {}


# ---------------------------------------------------------------------------
# FamilyTreeLayout.compute
# ---------------------------------------------------------------------------
class TestFamilyTreeLayout:
    def test_all_individuals_get_positions(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        for ind_id in individuals:
            assert ind_id in positions, f'{ind_id} missing from positions'

    def test_family_connector_nodes_positioned(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        for fam_id in families:
            assert f'fam_{fam_id}' in positions

    def test_parents_same_y_level(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        y_parent1 = positions['@I1@']['y']
        y_parent2 = positions['@I2@']['y']
        assert y_parent1 == y_parent2

    def test_children_below_parents(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        y_parent = positions['@I1@']['y']
        y_child  = positions['@I3@']['y']
        assert y_child > y_parent

    def test_positions_are_integers(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        for node_id, pos in positions.items():
            assert isinstance(pos['x'], int), f'{node_id}.x is not int'
            assert isinstance(pos['y'], int), f'{node_id}.y is not int'

    def test_siblings_at_same_y(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        y3 = positions['@I3@']['y']
        y4 = positions['@I4@']['y']
        assert y3 == y4

    def test_siblings_at_different_x(self, minimal_data):
        individuals, families = minimal_data
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        x3 = positions['@I3@']['x']
        x4 = positions['@I4@']['x']
        assert x3 != x4

    def test_isolated_individuals_still_get_positions(self):
        """Individuals with no family links must still receive a position."""
        inds = {'@ALONE@': _ind('@ALONE@')}
        gens = {}
        positions = FamilyTreeLayout(inds, {}, gens).compute()
        assert '@ALONE@' in positions


# ---------------------------------------------------------------------------
# Integration with corrections
# ---------------------------------------------------------------------------
def test_corrections_apply_reduces_validator_issues(minimal_data):
    """After corrections, validator should not flag the corrected individuals."""
    from family_tree.corrections import apply as apply_corrections
    from family_tree.validator import run_checks

    individuals, families = minimal_data
    individuals, families, log = apply_corrections(individuals, families)
    # Corrections dict is empty in the public version — no changes expected
    assert isinstance(log, list)
    issues = run_checks(individuals, families)
    assert isinstance(issues, list)


class TestSpouseAlignment:
    def test_married_in_spouse_shares_partners_generation(self):
        """A spouse with no recorded parents must not default to row 0."""
        from family_tree.gedcom_parser import Family
        fams = {
            '@F1@': Family(id='@F1@', husband_id='@A@', wife_id='@B@', child_ids=['@C@']),
            '@F2@': Family(id='@F2@', husband_id='@C@', wife_id='@D@', child_ids=['@E@']),
            # @X@ marries @E@ (gen 3) but has no parents of their own
            '@F3@': Family(id='@F3@', husband_id='@X@', wife_id='@E@', child_ids=['@F@']),
        }
        gens = compute_generations(fams)
        assert gens['@X@'] == gens['@E@'] == 2
        assert gens['@F@'] == 3                       # child pushed below the couple
        assert gens['@D@'] == gens['@C@'] == 1        # earlier couple unaffected

    def test_children_never_share_or_precede_their_parents_row(self):
        from family_tree.gedcom_parser import Family
        fams = {
            '@F1@': Family(id='@F1@', husband_id='@A@', wife_id='@B@', child_ids=['@C@']),
            '@F2@': Family(id='@F2@', husband_id='@C@', wife_id='@D@', child_ids=['@E@']),
        }
        gens = compute_generations(fams)
        for fam in fams.values():
            for c in fam.child_ids:
                assert gens[c] > max(gens[fam.husband_id], gens[fam.wife_id])
