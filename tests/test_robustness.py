"""Safe defaults and tolerance of messy input (missing file, dangling references)."""
import os
import tempfile

import pytest

from family_tree.config import run_options
from family_tree.corrections import apply as apply_corrections
from family_tree.events import build_person_events
from family_tree.gedcom_parser import parse_gedcom
from family_tree.graph_builder import build_elements
from family_tree.layout_utils import FamilyTreeLayout, compute_generations
from family_tree.validator import run_checks

# Partial export: F1 refers to a husband and a child that have no INDI record,
# lists one child twice, and names a person as their own child.
MESSY = """\
0 HEAD
0 @I1@ INDI
1 NAME Ann /Lee/
1 SEX F
1 BIRT
2 DATE 1950
2 PLAC Leeds, England
1 FAMS @F1@
0 @I2@ INDI
1 NAME Bob /Lee/
1 SEX M
1 BIRT
2 DATE 1975
1 FAMC @F1@
0 @F1@ FAM
1 HUSB @I999@
1 WIFE @I1@
1 CHIL @I2@
1 CHIL @I2@
1 CHIL @I404@
1 CHIL @I1@
"""


def _write(text):
    fh = tempfile.NamedTemporaryFile('w', suffix='.ged', delete=False, encoding='utf-8')
    fh.write(text)
    fh.close()
    return fh.name


# ── dev-server defaults ──────────────────────────────────────────────────

def test_run_options_defaults_are_loopback_without_debugger():
    assert run_options({}) == {'host': '127.0.0.1', 'port': 8050, 'debug': False}


def test_run_options_debug_allowed_on_loopback():
    opts = run_options({'DEBUG': '1', 'PORT': '9000'})
    assert opts == {'host': '127.0.0.1', 'port': 9000, 'debug': True}


@pytest.mark.parametrize('host', ['0.0.0.0', '192.168.1.5', '::'])
def test_run_options_never_enables_debugger_on_public_interface(host, capsys):
    opts = run_options({'HOST': host, 'DEBUG': 'true'})
    assert opts['debug'] is False and opts['host'] == host
    assert 'remote code execution' in capsys.readouterr().out


def test_run_options_public_host_without_debug_is_allowed():
    assert run_options({'HOST': '0.0.0.0'})['host'] == '0.0.0.0'


# ── missing file ─────────────────────────────────────────────────────────

def test_missing_gedcom_gives_actionable_error(tmp_path):
    missing = str(tmp_path / 'nope.ged')
    with pytest.raises(FileNotFoundError) as exc:
        parse_gedcom(missing)
    msg = str(exc.value)
    assert 'nope.ged' in msg and 'GED_FILE' in msg


def test_directory_is_not_accepted_as_gedcom(tmp_path):
    with pytest.raises(FileNotFoundError):
        parse_gedcom(str(tmp_path))


# ── dangling references and duplicates ───────────────────────────────────

def test_graph_has_no_edges_to_missing_nodes_or_duplicate_ids():
    path = _write(MESSY)
    try:
        inds, fams = parse_gedcom(path)
    finally:
        os.unlink(path)
    gens = compute_generations(fams)
    els = build_elements(inds, fams, gens, FamilyTreeLayout(inds, fams, gens).compute())

    ids = [e['data']['id'] for e in els]
    assert len(ids) == len(set(ids))
    nodes = {e['data']['id'] for e in els if 'source' not in e['data']}
    for e in els:
        d = e['data']
        if 'source' in d:
            assert d['source'] in nodes and d['target'] in nodes, d['id']
    assert 'fc_@F1@_@I2@' in ids                      # the real child keeps exactly one edge
    assert ids.count('fc_@F1@_@I2@') == 1
    assert not any('I999' in i or 'I404' in i for i in ids)


def test_whole_pipeline_survives_messy_input():
    path = _write(MESSY)
    try:
        inds, fams = parse_gedcom(path)
    finally:
        os.unlink(path)
    inds, fams, _ = apply_corrections(inds, fams)
    run_checks(inds, fams)                                 # must not raise
    events = build_person_events(inds, fams)
    assert set(events) == {'@I1@', '@I2@'}
    assert events['@I1@'][0]['place'] == 'Leeds, England'
