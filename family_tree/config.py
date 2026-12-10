from __future__ import annotations

import os

NODE_WIDTH = 112
NODE_HEIGHT = 54


def ged_path() -> str:
    """The GEDCOM file to load: ``$GED_FILE`` if set, else ``data/family_tree.ged`` (relative
    to the working directory).  Read on every call so ``.env`` files and tests can set it late."""
    return os.environ.get('GED_FILE') or os.path.join('data', 'family_tree.ged')


def names_path() -> str | None:
    """Optional file of Russian name spellings: ``$NAMES_FILE``, else ``data/names_ru.json`` when it
    exists, else ``None`` (names are then transliterated automatically)."""
    explicit = os.environ.get('NAMES_FILE')
    if explicit:
        return explicit
    default = os.path.join('data', 'names_ru.json')
    return default if os.path.isfile(default) else None


def corrections_path() -> str | None:
    """Optional JSON file of data corrections: ``$CORRECTIONS_FILE`` if set."""
    return os.environ.get('CORRECTIONS_FILE') or None


COLORS = {
    'male': '#4F86B5',
    'male_border': '#8EC1EB',
    'female': '#B56A92',
    'female_border': '#E0A3C4',
    'unknown': '#6B7280',
    'unknown_border': '#A0A7B4',
    'edge_parent_child': '#8A94A8',
    'edge_spousal': '#D4860A',
    'edge_divorced': '#CC4444',
    'selected_border': '#FF8C00',
    'highlight_border': '#22AA44',
    'background': '#1a1a2e',
}

PRESET_LAYOUT = {
    'name': 'preset',
    'animate': False,
    'fit': True,
    'padding': 80,
}

# One colour per person/branch, reused by the Timeline, Map and person panel.
PERSON_COLORS = [
    '#4CC9F0', '#F72585', '#B8DE29', '#FF9F1C', '#9B5DE5',
    '#06D6A0', '#EF476F', '#FFD166', '#118AB2', '#C77DFF',
]


_LOOPBACK = ('127.0.0.1', 'localhost', '::1')


def run_options(env=None) -> dict:
    """Host/port/debug for the development server (``family-tree serve``).

    Defaults are safe: loopback only, debugger off.  Set ``HOST`` to expose the
    app and ``DEBUG=1`` for hot reload.  Werkzeug's debugger allows arbitrary
    code execution, so debug is switched off (with a warning) whenever the host
    is not a loopback address.  Production should use gunicorn instead.
    """
    env = os.environ if env is None else env
    host  = env.get('HOST', '127.0.0.1')
    port  = int(env.get('PORT', '8050'))
    debug = env.get('DEBUG', '').strip().lower() in ('1', 'true', 'yes', 'on')
    if debug and host not in _LOOPBACK:
        print(f'WARNING: DEBUG ignored because HOST={host!r} is not a loopback address; '
              'the debugger would allow remote code execution.')
        debug = False
    return {'host': host, 'port': port, 'debug': debug}
