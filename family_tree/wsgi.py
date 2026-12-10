"""WSGI entry point: ``gunicorn family_tree.wsgi:server -w 1``.

Configuration comes from the environment (a ``.env`` file is read too):
``GED_FILE``, ``PLACES_FILE``, ``CORRECTIONS_FILE``, ``NAMES_FILE`` (Russian name spellings;
default ``data/names_ru.json`` if present), ``DEFAULT_LANG`` (``en`` or ``ru``) and ``APP_PASSWORD``.
Use a single worker: the parsed tree is held in process memory.
"""
from dotenv import load_dotenv

load_dotenv()

from .app import create_app  # noqa: E402  (must come after the environment is loaded)

app = create_app()
server = app.server
