"""The data loader and the ``family-tree`` command line."""
import json
import os
import subprocess
import sys

import pytest

from family_tree import __version__, cli
from family_tree.data import load_family, year_bounds_for
from tests.conftest import SAMPLE_GED, SAMPLE_PLACES

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


# ── data loader ──────────────────────────────────────────────────────────

def test_load_family_builds_everything_the_app_needs():
    d = load_family(SAMPLE_GED)
    assert (d.total_people, d.total_families) == (25, 8)
    assert d.names[next(iter(d.names))] != 'Unknown'
    assert not any(k.startswith('fam_') for k in d.person_data) and len(d.person_data) == 25
    assert len(d.elements) > 25 and d.positions and d.generations
    lo, hi = d.year_bounds
    assert lo % 10 == 0 and hi % 10 == 0 and lo <= 1875 and hi >= 2020
    assert d.corrections_log == []


def test_year_bounds_round_outwards_to_decades():
    def ev(y):
        return {'year': y}

    assert year_bounds_for({'a': [ev(1875), ev(1990)], 'b': [ev(None), ev(2011)]}) == (1870, 2020)
    assert year_bounds_for({'a': [ev(1900)]}) == (1900, 1900)
    assert year_bounds_for({}) == (1800, 2000) and year_bounds_for({'a': [ev(None)]}) == (1800, 2000)


# ── command line ─────────────────────────────────────────────────────────

def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(['--version'])
    assert exc.value.code == 0 and __version__ in capsys.readouterr().out


def test_a_command_is_required(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 2 and 'COMMAND' in capsys.readouterr().err


def test_check_lists_the_sample_issues(capsys):
    assert cli.main(['check', SAMPLE_GED]) == 0
    out = capsys.readouterr().out
    assert '25 people, 8 families' in out
    assert '2 data issue(s): 1 error(s), 1 warning(s)' in out
    assert '[x] Early marriage: Helen Price' in out and '[!] Early marriage: Samuel Kowal' in out


def test_check_strict_fails_when_there_are_problems(capsys):
    assert cli.main(['check', SAMPLE_GED, '--strict']) == 1


def test_check_with_corrections_reports_the_fixes(tmp_path, capsys):
    ids = {i.full_name: i.id for i in load_family(SAMPLE_GED).individuals.values()}
    fix = tmp_path / 'fix.json'
    fix.write_text(json.dumps({'individuals': {
        ids['Samuel Kowal']: {'birth_year': None, 'birth_date': ''},
        ids['Helen Price']:  {'birth_year': None, 'birth_date': ''}}}), encoding='utf-8')
    assert cli.main(['check', SAMPLE_GED, '--corrections', str(fix), '--strict']) == 0
    out = capsys.readouterr().out
    assert 'corrections: FIXED Samuel Kowal' in out and '0 data issue(s)' in out


@pytest.mark.parametrize('argv,needle', [
    (['check', '/nonexistent/x.ged'], 'GEDCOM file not found'),
    (['serve', '/nonexistent/x.ged'], 'GEDCOM file not found'),
    (['check', SAMPLE_GED, '--corrections', '/nonexistent/c.json'], 'Corrections file not found'),
])
def test_bad_paths_are_a_one_line_error_and_exit_2_without_a_traceback(argv, needle, capsys):
    assert cli.main(argv) == 2
    err = capsys.readouterr().err
    assert needle in err and err.startswith('family-tree: error:') and 'Traceback' not in err


def test_bad_corrections_json_is_reported(tmp_path, capsys):
    bad = tmp_path / 'bad.json'
    bad.write_text('[1, 2]', encoding='utf-8')
    assert cli.main(['check', SAMPLE_GED, '--corrections', str(bad)]) == 2
    assert 'expected a JSON object' in capsys.readouterr().err


def test_places_command_reports_the_sample_as_fully_resolved(capsys):
    assert cli.main(['places', SAMPLE_GED, '--places', SAMPLE_PLACES]) == 0
    assert '14 distinct places: 14 resolved, 0 not yet looked up, 0 unresolved' in capsys.readouterr().out


@pytest.fixture()
def captured_run(monkeypatch):
    """Capture the arguments the development server would be started with."""
    import dash
    calls = []
    monkeypatch.setattr(dash.Dash, 'run', lambda self, **kw: calls.append(kw))
    for v in ('HOST', 'PORT', 'DEBUG', 'GED_FILE', 'PLACES_FILE', 'APP_PASSWORD', 'CORRECTIONS_FILE'):
        monkeypatch.delenv(v, raising=False)
    return calls


def test_serve_defaults_are_loopback_without_debug(captured_run, capsys):
    assert cli.main(['serve', SAMPLE_GED, '--places', SAMPLE_PLACES]) == 0
    assert captured_run == [{'host': '127.0.0.1', 'port': 8050, 'debug': False}]
    assert '25 people, 8 families -> http://localhost:8050' in capsys.readouterr().out


def test_serve_flags_override_the_environment(captured_run, monkeypatch):
    monkeypatch.setenv('PORT', '9999')
    cli.main(['serve', SAMPLE_GED, '--places', SAMPLE_PLACES, '--port', '8123', '--debug'])
    assert captured_run == [{'host': '127.0.0.1', 'port': 8123, 'debug': True}]


def test_serve_never_enables_the_debugger_on_a_public_interface(captured_run, capsys):
    cli.main(['serve', SAMPLE_GED, '--places', SAMPLE_PLACES, '--host', '0.0.0.0', '--debug'])
    assert captured_run[0]['debug'] is False and captured_run[0]['host'] == '0.0.0.0'
    assert 'remote code execution' in capsys.readouterr().out


def test_demo_serves_the_bundled_sample(captured_run, capsys):
    assert cli.main(['demo', '--port', '8055']) == 0
    out = capsys.readouterr().out
    assert 'fictional family' in out and '25 people' in out
    assert captured_run == [{'host': '127.0.0.1', 'port': 8055, 'debug': False}]


def test_the_bundled_sample_ships_with_the_package():
    assert os.path.isfile(cli.SAMPLE_GED) and os.path.isfile(cli.SAMPLE_PLACES)
    assert os.path.dirname(cli.SAMPLE_GED).endswith(os.path.join('family_tree', 'sample'))


def test_module_entry_point_runs_the_same_command():
    env = {k: v for k, v in os.environ.items() if k not in ('GED_FILE', 'PLACES_FILE')}
    env['PYTHONPATH'] = ROOT
    r = subprocess.run([sys.executable, '-m', 'family_tree', 'check', SAMPLE_GED],
                       capture_output=True, text=True, env=env, cwd='/tmp')
    assert r.returncode == 0 and '25 people' in r.stdout
    h = subprocess.run([sys.executable, '-m', 'family_tree', '--help'], capture_output=True, text=True,
                       env=env, cwd='/tmp')
    assert all(c in h.stdout for c in ('serve', 'demo', 'places', 'check'))
