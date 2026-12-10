"""Family Tree — the Dash application factory.

``create_app`` builds a complete, independent app: nothing happens at import time.
Use it directly, via the ``family-tree`` command, or through
``family_tree.wsgi:server`` for gunicorn.
"""
from __future__ import annotations

import hmac
import os

import dash
import dash_bootstrap_components as dbc
from dash import ClientsideFunction, Input, Output
from flask import Flask, Response, request

from .callbacks import register_callbacks
from .config import corrections_path, ged_path, names_path
from .corrections import Corrections, load_corrections
from .data import FamilyData, load_family
from .layout import build_layout
from .names import NameBook

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')


def create_app(
    ged_file: str | None = None,
    places_file: str | None = None,
    password: str | None = None,
    corrections: Corrections | str | None = None,
    data: FamilyData | None = None,
    names: NameBook | str | None = None,
) -> dash.Dash:
    """Build the app.

    ged_file     GEDCOM file to load (default: ``$GED_FILE`` or ``data/family_tree.ged``).
    places_file  JSON place lookup for the map (default: ``$PLACES_FILE`` or ``data/places.json``).
    password     HTTP Basic password protecting every page; ``None`` reads ``$APP_PASSWORD``,
                 an empty string disables protection.
    corrections  a :class:`Corrections`, or a path to a corrections JSON file
                 (default: ``$CORRECTIONS_FILE`` if set).
    data         already-loaded :class:`FamilyData`, to skip loading *ged_file*.
    names        a :class:`NameBook`, or a path to a names JSON file, with Russian spellings of
                 people's names for the RU button (default: ``$NAMES_FILE`` or ``data/names_ru.json``;
                 anything missing is transliterated).
    """
    if data is None:
        data = load_family(ged_file or ged_path(), _resolve_corrections(corrections),
                           _resolve_names(names))

    app = dash.Dash(
        __name__,
        assets_folder=ASSETS,
        external_stylesheets=[dbc.themes.DARKLY],
        title='Family Tree',
        meta_tags=[{'name': 'viewport', 'content': 'width=device-width, initial-scale=1'}],
    )
    app.layout = build_layout(data)
    protect(app.server, os.environ.get('APP_PASSWORD', '') if password is None else password)
    _register_clientside(app)
    register_callbacks(app, data, places_file)
    app.family_data = data          # the loaded data, for tools and tests
    return app


def _resolve_corrections(corrections: Corrections | str | None) -> Corrections | None:
    """Accept a Corrections object, a file path, or None (then ``$CORRECTIONS_FILE`` if set)."""
    if isinstance(corrections, Corrections):
        return corrections
    path = corrections or corrections_path()
    return load_corrections(path) if path else None


def _resolve_names(names: NameBook | str | None) -> NameBook:
    """Accept a NameBook, a file path, or None (then ``$NAMES_FILE`` / ``data/names_ru.json``)."""
    if isinstance(names, NameBook):
        return names
    return NameBook.load(names or names_path())


def protect(server: Flask, password: str) -> None:
    """Require HTTP Basic auth (any username, this password) for every request.

    An empty *password* leaves the app open, which is the default for local use.
    """
    if not password:
        return
    expected = password.encode()

    @server.before_request
    def require_auth():
        auth = request.authorization
        supplied = ((auth.password if auth else None) or '').encode()   # e.g. a Digest header carries no password
        if not auth or not hmac.compare_digest(supplied, expected):
            return Response('Family Tree — authentication required.', 401,
                            {'WWW-Authenticate': 'Basic realm="Family Tree"'})


def _register_clientside(app: dash.Dash) -> None:
    """Wire the browser-side callbacks defined in ``assets/family_tree.js``."""
    app.clientside_callback(
        ClientsideFunction(namespace='family_tree', function_name='panTo'),
        Output('family-graph', 'pan'), Output('family-graph', 'zoom'),
        Input('pan-to-store', 'data'), prevent_initial_call=True)
    app.clientside_callback(
        ClientsideFunction(namespace='family_tree', function_name='hover'),
        Output('hover-init', 'data'), Input('family-graph', 'id'))
    app.clientside_callback(
        ClientsideFunction(namespace='family_tree', function_name='colors'),
        Output('tree-color-sink', 'data'), Input('people-colors', 'data'))
    # Language: swap the names on the tree nodes, <html lang> and the page title.
    app.clientside_callback(
        ClientsideFunction(namespace='family_tree', function_name='setLanguage'),
        Output('lang-sink', 'data'), Input('lang', 'data'))
