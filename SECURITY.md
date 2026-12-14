# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please report privately through GitHub: **Security → Report a vulnerability** on
<https://github.com/abuchin/family-tree_public/security/advisories/new>.
Do not open a public issue, and do not attach a real GEDCOM file.

You can expect an acknowledgement within a week. This is a volunteer project, so fix times vary.

## Running it safely

Family data is personal. Out of the box the app listens on `127.0.0.1` only. If you let other people
reach it:

- set `APP_PASSWORD` (HTTP Basic) and serve over HTTPS, for example behind a reverse proxy;
- use a production server (`pip install ".[deploy]"`, then gunicorn), not the development server;
- never commit your `.ged`, `places.json` or corrections file (the `.gitignore` excludes `data/*.ged`).
