"""``create_app``: no import-time side effects, independent apps, password protection."""
import base64
import json
import os
import subprocess
import sys

import pytest

from family_tree.app import create_app, protect
from family_tree.data import load_family
from tests.conftest import SAMPLE_GED, SAMPLE_PLACES

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TINY = '0 HEAD\n0 @I1@ INDI\n1 NAME Ann /Lee/\n1 SEX F\n1 BIRT\n2 DATE 1950\n2 PLAC Leeds\n0 TRLR\n'


def basic(user, password):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()}


@pytest.fixture()
def tiny_ged(tmp_path):
    p = tmp_path / 'tiny.ged'
    p.write_text(TINY, encoding='utf-8')
    return str(p)


def run_python(code, env_extra=None, cwd=None):
    env = {k: v for k, v in os.environ.items() if k not in ('GED_FILE', 'PLACES_FILE', 'APP_PASSWORD',
                                                            'CORRECTIONS_FILE')}
    env.update(env_extra or {})
    env['PYTHONPATH'] = ROOT
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, cwd=cwd, env=env)


def test_importing_the_app_module_has_no_side_effects(tmp_path):
    """Previously importing the app loaded (and required) a data file."""
    r = run_python('import family_tree, family_tree.app, family_tree.callbacks; print("ok")', cwd=str(tmp_path))
    assert r.returncode == 0 and r.stdout.strip() == 'ok', r.stderr


def test_each_app_is_independent(tiny_ged):
    a = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='')
    b = create_app(tiny_ged, password='')
    assert (a.family_data.total_people, b.family_data.total_people) == (25, 1)
    assert a.server is not b.server and a.layout is not b.layout


def test_a_prebuilt_dataset_can_be_passed_in():
    data = load_family(SAMPLE_GED)
    app = create_app(data=data, places_file=SAMPLE_PLACES, password='')
    assert app.family_data is data
    assert app.server.test_client().get('/').status_code == 200


def test_missing_file_is_a_clear_error_not_a_crash_at_import(tmp_path):
    with pytest.raises(FileNotFoundError, match='GEDCOM file not found'):
        create_app(str(tmp_path / 'absent.ged'), password='')


def test_default_file_comes_from_the_environment(monkeypatch, tiny_ged):
    monkeypatch.setenv('GED_FILE', tiny_ged)
    assert create_app(password='').family_data.total_people == 1


# ── password protection ──────────────────────────────────────────────────

@pytest.fixture(scope='module')
def locked(tmp_path_factory):
    p = tmp_path_factory.mktemp('g') / 't.ged'
    p.write_text(TINY, encoding='utf-8')
    return create_app(str(p), password='s3cret').server.test_client()


def test_protected_app_rejects_anonymous_and_wrong_passwords(locked):
    anon = locked.get('/')
    assert anon.status_code == 401 and 'Basic' in anon.headers['WWW-Authenticate']
    assert locked.get('/', headers=basic('me', 'wrong')).status_code == 401
    assert locked.get('/', headers=basic('me', 's3cret!')).status_code == 401      # a longer string is wrong


def test_protected_app_accepts_the_password_with_any_username(locked):
    assert locked.get('/', headers=basic('anyone', 's3cret')).status_code == 200
    assert locked.get('/', headers=basic('', 's3cret')).status_code == 200


def test_every_endpoint_is_protected_not_just_the_page(locked):
    for path in ('/_dash-layout', '/_dash-dependencies', '/assets/family_tree.js'):
        assert locked.get(path).status_code == 401, path
        assert locked.get(path, headers=basic('u', 's3cret')).status_code == 200, path


def test_logins_without_a_password_are_rejected_not_a_server_error(locked):
    """A Digest header gives ``auth.password`` None; calling ``.encode()`` on it used to be a 500."""
    digest = {'Authorization': 'Digest username="me", realm="x", nonce="n", uri="/", response="r"'}
    assert locked.get('/', headers=digest).status_code == 401
    assert locked.get('/', headers=basic('me', '')).status_code == 401              # "user:" (empty password)
    raw = {'Authorization': 'Basic ' + base64.b64encode(b'justausername').decode()}
    assert locked.get('/', headers=raw).status_code == 401                          # no colon at all
    assert locked.get('/', headers={'Authorization': 'Basic !!!notbase64'}).status_code == 401


def test_empty_password_leaves_the_app_open(tiny_ged):
    assert create_app(tiny_ged, password='').server.test_client().get('/').status_code == 200


def test_password_defaults_to_the_environment(monkeypatch, tiny_ged):
    monkeypatch.setenv('APP_PASSWORD', 'fromenv')
    client = create_app(tiny_ged).server.test_client()
    assert client.get('/').status_code == 401
    assert client.get('/', headers=basic('u', 'fromenv')).status_code == 200
    monkeypatch.setenv('APP_PASSWORD', 'fromenv')
    assert create_app(tiny_ged, password='').server.test_client().get('/').status_code == 200   # explicit wins


def test_protect_is_a_noop_without_a_password():
    from flask import Flask
    srv = Flask('x')
    protect(srv, '')
    assert srv.before_request_funcs == {}


# ── corrections wiring ───────────────────────────────────────────────────

def test_corrections_can_be_given_as_a_path_or_via_the_environment(tmp_path, monkeypatch):
    ged = tmp_path / 'c.ged'
    ged.write_text('0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 BIRT\n2 DATE 1900\n0 TRLR\n', encoding='utf-8')
    fix = tmp_path / 'fix.json'
    fix.write_text(json.dumps({'individuals': {'@I1@': {'birth_year': 1850, 'birth_date': '1850'}}}), encoding='utf-8')
    assert create_app(str(ged), corrections=str(fix), password='').family_data.individuals['@I1@'].birth_year == 1850
    monkeypatch.setenv('CORRECTIONS_FILE', str(fix))
    assert create_app(str(ged), password='').family_data.individuals['@I1@'].birth_year == 1850
    monkeypatch.delenv('CORRECTIONS_FILE')
    assert create_app(str(ged), password='').family_data.individuals['@I1@'].birth_year == 1900


# ── assets and the WSGI entry point ──────────────────────────────────────

def test_the_javascript_asset_is_served_and_registers_its_namespace():
    app = create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, password='')
    resp = app.server.test_client().get('/assets/family_tree.js')
    body = resp.get_data(as_text=True)
    assert resp.status_code == 200
    for fn in ('panTo', 'hover', 'colors'):
        assert f'{fn}: function' in body


def test_wsgi_server_reads_its_configuration_from_the_environment(tmp_path):
    code = ('from family_tree.wsgi import server; c = server.test_client(); '
            'import json; print(json.dumps([c.get("/").status_code, c.get("/_dash-layout").status_code]))')
    ok = run_python(code, {'GED_FILE': SAMPLE_GED, 'PLACES_FILE': SAMPLE_PLACES}, cwd=str(tmp_path))
    assert ok.returncode == 0, ok.stderr
    assert json.loads(ok.stdout.strip().splitlines()[-1]) == [200, 200]
    locked = run_python(code.replace('c.get("/").status_code', 'c.get("/").status_code'),
                        {'GED_FILE': SAMPLE_GED, 'APP_PASSWORD': 'pw'}, cwd=str(tmp_path))
    assert json.loads(locked.stdout.strip().splitlines()[-1]) == [401, 401]


def test_wsgi_without_a_data_file_fails_with_the_helpful_message(tmp_path):
    r = run_python('import family_tree.wsgi', cwd=str(tmp_path))
    assert r.returncode != 0 and 'GEDCOM file not found' in r.stderr and 'GED_FILE' in r.stderr
