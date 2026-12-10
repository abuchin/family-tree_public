"""Shared fixtures and helpers for the test suite."""
import pytest

from family_tree.gedcom_parser import parse_gedcom
from family_tree.layout_utils import compute_generations, FamilyTreeLayout
from family_tree.graph_builder import build_elements

# ---------------------------------------------------------------------------
# Minimal GEDCOM used as a self-contained fixture (no file I/O)
# ---------------------------------------------------------------------------
MINIMAL_GEDCOM = """\
0 HEAD
1 GEDC
2 VERS 5.5.1
0 @I1@ INDI
1 NAME John /Smith/
2 GIVN John
2 SURN Smith
1 SEX M
1 BIRT
2 DATE 1 JAN 1950
1 DEAT
2 DATE 15 MAR 2020
2 PLAC London, England
0 @I2@ INDI
1 NAME Jane /Doe/
2 GIVN Jane
2 SURN Doe
1 SEX F
1 BIRT
2 DATE 5 MAR 1955
0 @I3@ INDI
1 NAME Alice /Smith/
2 GIVN Alice
2 SURN Smith
1 SEX F
1 BIRT
2 DATE 10 JUN 1980
1 FAMS @F1@
0 @I4@ INDI
1 NAME Bob /Smith/
2 GIVN Bob
2 SURN Smith
1 SEX M
1 BIRT
2 DATE 22 DEC 1982
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 CHIL @I4@
1 MARR
2 DATE 20 JUN 1979
2 PLAC New York, USA
0 TRLR
"""

DIVORCED_GEDCOM = """\
0 HEAD
0 @I10@ INDI
1 NAME Peter /Jones/
1 SEX M
1 BIRT
2 DATE 1960
0 @I11@ INDI
1 NAME Mary /Jones/
1 SEX F
1 BIRT
2 DATE 1962
0 @F10@ FAM
1 HUSB @I10@
1 WIFE @I11@
1 DIV
1 MARR
2 DATE 1985
0 TRLR
"""


def _parse_string(gedcom_text: str):
    """Parse a GEDCOM string without touching the filesystem."""
    import tempfile, os
    with tempfile.NamedTemporaryFile(mode='w', suffix='.ged', delete=False, encoding='utf-8') as f:
        f.write(gedcom_text)
        path = f.name
    try:
        return parse_gedcom(path)
    finally:
        os.unlink(path)


@pytest.fixture
def minimal_data():
    """Parsed individuals and families from MINIMAL_GEDCOM."""
    return _parse_string(MINIMAL_GEDCOM)


@pytest.fixture
def divorced_data():
    """Parsed individuals and families from DIVORCED_GEDCOM."""
    return _parse_string(DIVORCED_GEDCOM)


@pytest.fixture
def minimal_elements(minimal_data):
    """Full Cytoscape elements (nodes + edges) from the minimal fixture."""
    individuals, families = minimal_data
    gens      = compute_generations(families)
    positions = FamilyTreeLayout(individuals, families, gens).compute()
    return build_elements(individuals, families, gens, positions)


# ---------------------------------------------------------------------------
# Whole-app fixtures: the bundled fictional sample family
# ---------------------------------------------------------------------------
import os as _os

_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '..'))
SAMPLE_GED    = _os.path.join(_ROOT, 'family_tree', 'sample', 'sample_family.ged')
SAMPLE_PLACES = _os.path.join(_ROOT, 'family_tree', 'sample', 'sample_places.json')


@pytest.fixture(scope='session')
def sample_app():
    """An app built by ``create_app`` from the bundled sample family and its place lookup."""
    from types import SimpleNamespace
    from family_tree.app import create_app

    app = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='')
    d = app.family_data
    assert d.total_people == 25
    return SimpleNamespace(app=app, data=d, names=d.names, individuals=d.individuals,
                           families=d.families, issues=d.issues, total_people=d.total_people,
                           total_families=d.total_families, year_bounds=d.year_bounds)


@pytest.fixture(scope='session')
def dash_call(sample_app):
    """Call a Dash callback through the real ``/_dash-update-component`` endpoint.

    ``dash_call('selection.data', inputs=[...], changed='map-graph.clickData', state=[...])``
    returns ``(status, payload)``; status 204 means the callback raised PreventUpdate.
    """
    client = sample_app.app.server.test_client()
    client.get('/')                                           # runs Dash's layout validation
    deps = client.get('/_dash-dependencies').get_json()

    def _wire(spec, value):
        """A wildcard (ALL) input is sent as a list of ``{id, property, value}`` entries;
        pass it as ``[(component_id_dict, value), ...]``."""
        if isinstance(spec['id'], str) and spec['id'].startswith('{'):
            return [{'id': cid, 'property': spec['property'], 'value': v} for cid, v in value]
        return {'id': spec['id'], 'property': spec['property'], 'value': value}

    def call(output, inputs, changed, state=None):
        dep = next(d for d in deps if output in d['output'])
        outs = [{'id': o.rsplit('.', 1)[0], 'property': o.rsplit('.', 1)[1]}
                for o in dep['output'].strip('.').split('...') if o]
        body = {
            'output': dep['output'],
            'outputs': outs if len(outs) > 1 else outs[0],
            # Inputs the test does not mention (e.g. the language) are sent as None, as Dash needs
            # every declared input; None means "default language" to the callbacks.
            'inputs': [_wire(i, v) for i, v in zip(
                dep['inputs'], [*inputs, *[None] * (len(dep['inputs']) - len(inputs))], strict=True)],
            'changedPropIds': [changed],
        }
        if dep.get('state'):
            given = list(state or [])
            body['state'] = [{'id': s['id'], 'property': s['property'], 'value': v}
                             for s, v in zip(dep['state'],
                                             [*given, *[None] * (len(dep['state']) - len(given))],
                                             strict=True)]
        resp = client.post('/_dash-update-component', json=body)
        return resp.status_code, (resp.get_json(silent=True) or {}).get('response')

    return call


@pytest.fixture(scope='session')
def pid(sample_app):
    """Look up a sample person's GEDCOM id by display name."""
    by_name = {n: i for i, n in sample_app.names.items()}
    return lambda name: by_name[name]


@pytest.fixture(scope='session')
def fire(sample_app, dash_call):
    """Fire one named input at the selection callback and return ``(status, new_selection)``.

    ``fire('family-mode-btn.n_clicks', 1, state)`` or, for a pattern-matching
    component, ``fire(({'type': 'remove-person', 'index': pid}, 1), state=...)``.
    All other inputs are left empty, as they are when only one thing was clicked.
    """
    import json
    client = sample_app.app.server.test_client()
    client.get('/')
    dep = next(d for d in client.get('/_dash-dependencies').get_json() if d['output'] == 'selection.data')

    def go(trigger, value=1, state=None):
        inputs, changed = [], None
        if isinstance(trigger, tuple):                                  # (component id dict, value)
            cid, value = trigger
            changed = json.dumps(cid, separators=(',', ':'), sort_keys=True) + '.n_clicks'
        else:
            changed = trigger
        for spec in dep['inputs']:
            is_pattern = isinstance(spec['id'], str) and spec['id'].startswith('{')
            if is_pattern:
                match = isinstance(trigger, tuple) and json.loads(spec['id'])['type'] == trigger[0]['type']
                inputs.append([(trigger[0], value)] if match else [])
            else:
                hit = not isinstance(trigger, tuple) and trigger == f"{spec['id']}.{spec['property']}"
                inputs.append(value if hit else None)
        from family_tree.selection import fresh
        status, out = dash_call('selection.data', inputs, changed, [state if state is not None else fresh()])
        return status, (out or {}).get('selection', {}).get('data')

    return go
