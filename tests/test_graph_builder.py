"""Tests for graph_builder: element generation, labels, classes, and edge types."""
from family_tree.gedcom_parser import Individual
from family_tree.graph_builder import build_elements, _lifespan, _node_label, _node_classes


# ---------------------------------------------------------------------------
# _lifespan
# ---------------------------------------------------------------------------
class TestLifespan:
    def _ind(self, birth=None, death=None):
        ind = Individual(id='@I1@')
        ind.birth_year = birth
        ind.death_year = death
        return ind

    def test_both_years(self):
        assert _lifespan(self._ind(1900, 1970)) == '1900 – 1970'

    def test_birth_only(self):
        assert _lifespan(self._ind(1900, None)) == 'b. 1900'

    def test_death_only(self):
        assert _lifespan(self._ind(None, 1970)) == 'd. 1970'

    def test_neither(self):
        assert _lifespan(self._ind()) == '?'


# ---------------------------------------------------------------------------
# _node_label
# ---------------------------------------------------------------------------
class TestNodeLabel:
    def _ind(self, given='', surname=''):
        ind = Individual(id='@I1@')
        ind.given_name = given
        ind.surname    = surname
        return ind

    def test_both_parts_split_on_newline(self):
        label = _node_label(self._ind('John', 'Smith'))
        assert label == 'John\nSmith'

    def test_given_name_only(self):
        assert _node_label(self._ind('John', '')) == 'John'

    def test_surname_only(self):
        assert _node_label(self._ind('', 'Smith')) == 'Smith'

    def test_unknown_given_name_excluded(self):
        # 'Unknown' should not appear in label; surname used instead
        label = _node_label(self._ind('Unknown', 'Smith'))
        assert 'Unknown' not in label
        assert 'Smith' in label

    def test_no_data_returns_unknown(self):
        assert _node_label(self._ind('', '')) == 'Unknown'


# ---------------------------------------------------------------------------
# _node_classes
# ---------------------------------------------------------------------------
class TestNodeClasses:
    def _ind(self, sex='U', deceased=False, full_name='Test Person'):
        ind = Individual(id='@I1@')
        ind.sex         = sex
        ind.is_deceased = deceased
        ind.full_name   = full_name
        return ind

    def test_male_class(self):
        assert 'male' in _node_classes(self._ind(sex='M'))

    def test_female_class(self):
        assert 'female' in _node_classes(self._ind(sex='F'))

    def test_unknown_sex_class(self):
        assert 'unknown-sex' in _node_classes(self._ind(sex='U'))

    def test_deceased_class(self):
        assert 'deceased' in _node_classes(self._ind(deceased=True))

    def test_living_class(self):
        assert 'living' in _node_classes(self._ind(deceased=False))

    def test_no_data_class_for_unknown_name(self):
        assert 'no-data' in _node_classes(self._ind(full_name='Unknown'))

    def test_no_data_class_for_empty_name(self):
        assert 'no-data' in _node_classes(self._ind(full_name=''))


# ---------------------------------------------------------------------------
# build_elements — integration
# ---------------------------------------------------------------------------
class TestBuildElements:
    def test_person_node_count(self, minimal_data, minimal_elements):
        individuals, _ = minimal_data
        person_nodes = [
            e for e in minimal_elements
            if 'source' not in e['data'] and not e['data']['id'].startswith('fam_')
        ]
        assert len(person_nodes) == len(individuals)

    def test_family_node_exists(self, minimal_data, minimal_elements):
        _, families = minimal_data
        fam_nodes = [
            e for e in minimal_elements
            if 'source' not in e['data'] and e['data']['id'].startswith('fam_')
        ]
        assert len(fam_nodes) == len(families)

    def test_spousal_edges_exist(self, minimal_elements):
        spousal = [
            e for e in minimal_elements
            if e.get('data', {}).get('edge_type') == 'spousal'
        ]
        # Family @F1@ has husband + wife → 2 spousal edges
        assert len(spousal) == 2

    def test_parent_child_edges_exist(self, minimal_elements):
        pc = [
            e for e in minimal_elements
            if e.get('data', {}).get('edge_type') == 'parent_child'
        ]
        # Family @F1@ has 2 children → 2 parent-child edges
        assert len(pc) == 2

    def test_person_node_data_fields(self, minimal_elements):
        node = next(
            e for e in minimal_elements
            if e.get('data', {}).get('id') == '@I1@'
        )
        d = node['data']
        assert d['given_name']  == 'John'
        assert d['surname']     == 'Smith'
        assert d['sex']         == 'M'
        assert d['birth_year']  == 1950
        assert d['death_year']  == 2020
        assert d['is_deceased'] is True
        assert 'lifespan'       in d
        assert 'generation'     in d

    def test_positions_embedded_when_provided(self, minimal_data):
        individuals, families = minimal_data
        from family_tree.layout_utils import compute_generations, FamilyTreeLayout
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        elements  = build_elements(individuals, families, gens, positions)
        person    = next(e for e in elements if e['data'].get('id') == '@I1@')
        assert 'position' in person
        assert 'x' in person['position']
        assert 'y' in person['position']

    def test_no_positions_when_none_passed(self, minimal_data):
        individuals, families = minimal_data
        from family_tree.layout_utils import compute_generations
        gens     = compute_generations(families)
        elements = build_elements(individuals, families, gens, positions=None)
        person   = next(e for e in elements if e['data'].get('id') == '@I1@')
        assert 'position' not in person

    def test_divorced_family_node_class(self, divorced_data):
        individuals, families = divorced_data
        from family_tree.layout_utils import compute_generations, FamilyTreeLayout
        gens      = compute_generations(families)
        positions = FamilyTreeLayout(individuals, families, gens).compute()
        elements  = build_elements(individuals, families, gens, positions)
        fam_node  = next(
            e for e in elements
            if e['data'].get('id') == 'fam_@F10@'
        )
        assert 'divorced' in fam_node['classes']

    def test_maiden_name_shown_in_full_name(self):
        ind            = Individual(id='@I99@')
        ind.full_name  = 'Jane Smith'
        ind.given_name = 'Jane'
        ind.surname    = 'Smith'
        ind.maiden_name = 'Doe'
        elements = build_elements({'@I99@': ind}, {}, {})
        node     = next(e for e in elements if e['data']['id'] == '@I99@')
        assert 'née Doe' in node['data']['full_name']
