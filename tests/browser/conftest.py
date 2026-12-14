"""Shared fixtures for the browser tests: the app on a free port, and a real browser."""
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

pytestmark = pytest.mark.browser
playwright_sync = pytest.importorskip('playwright.sync_api')

from tests.browser.helpers import CY, ROOT, SAMPLE_GED, SAMPLE_NAMES, SAMPLE_PLACES


@pytest.fixture(scope='module')
def server():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items()
           if k not in ('GED_FILE', 'PLACES_FILE', 'APP_PASSWORD', 'NAMES_FILE', 'DEFAULT_LANG')}
    proc = subprocess.Popen([sys.executable, '-m', 'family_tree', 'serve', SAMPLE_GED,
                             '--places', SAMPLE_PLACES, '--names', SAMPLE_NAMES,
                             '--host', '127.0.0.1', '--port', str(port)],
                            cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    url = f'http://127.0.0.1:{port}/'
    try:
        for _ in range(120):
            if proc.poll() is not None:
                pytest.fail('app exited early:\n' + proc.stdout.read().decode(errors='replace'))
            try:
                if urllib.request.urlopen(url, timeout=2).status == 200:
                    break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail('app did not start')
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


# Keeps Chromium from crashing on small CI runners ("Target crashed") by not using /dev/shm.
CHROMIUM_ARGS = ['--disable-dev-shm-usage']


@pytest.fixture(scope='module')
def browser():
    with playwright_sync.sync_playwright() as p:
        for kwargs in ({'channel': 'chrome'}, {}):
            try:
                b = p.chromium.launch(headless=True, args=CHROMIUM_ARGS, **kwargs)
                break
            except Exception:
                b = None
        if b is None:
            pytest.skip('no Chrome/Chromium available for Playwright')
        yield b
        b.close()


@pytest.fixture()
def page(browser, server):
    pg = browser.new_page(viewport={'width': 1500, 'height': 900})
    pg.errors, pg.console_errors = [], []
    pg.on('pageerror', lambda e: pg.errors.append(str(e)))
    pg.on('console', lambda m: pg.console_errors.append(m.text) if m.type == 'error' else None)
    pg.goto(server, wait_until='networkidle')
    pg.wait_for_function(f"{CY} && {CY}.nodes().length > 0", timeout=30000)
    pg.evaluate(f"{CY}.fit(undefined, 60)")
    pg.wait_for_timeout(300)
    yield pg
    pg.close()


