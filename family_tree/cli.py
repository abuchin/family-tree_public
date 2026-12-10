"""The ``family-tree`` command line.

    family-tree serve FILE.ged      explore a GEDCOM file in the browser
    family-tree demo                explore the bundled fictional sample family
    family-tree places FILE.ged     find coordinates for the places in a file
    family-tree check FILE.ged      list data-quality problems (impossible ages, ...)
    family-tree names FILE.ged      review the Russian spellings of people's names
"""
from __future__ import annotations

import argparse
import os
import sys

from . import __version__

SAMPLE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sample')
SAMPLE_GED = os.path.join(SAMPLE_DIR, 'sample_family.ged')
SAMPLE_PLACES = os.path.join(SAMPLE_DIR, 'sample_places.json')
SAMPLE_NAMES = os.path.join(SAMPLE_DIR, 'sample_names_ru.json')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='family-tree',
        description='Explore a GEDCOM family tree as a Tree, a Timeline and a Map.')
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    sub = parser.add_subparsers(dest='command', required=True, metavar='COMMAND')

    def server_options(p: argparse.ArgumentParser) -> None:
        p.add_argument('--host', help='address to listen on (default 127.0.0.1, or $HOST)')
        p.add_argument('--port', type=int, help='port (default 8050, or $PORT)')
        p.add_argument('--debug', action='store_true',
                       help='hot reload and the Flask debugger; ignored unless the host is a '
                            'loopback address, because the debugger allows remote code execution')

    serve = sub.add_parser('serve', help='explore a GEDCOM file in the browser',
                           description='Explore a GEDCOM file in the browser. Set APP_PASSWORD to '
                                       'require a password.')
    serve.add_argument('gedcom', help='path to a GEDCOM (.ged) file')
    serve.add_argument('--places', metavar='FILE',
                       help='place lookup JSON for the map (default: $PLACES_FILE or data/places.json)')
    serve.add_argument('--corrections', metavar='FILE',
                       help='JSON file of data corrections (default: $CORRECTIONS_FILE)')
    serve.add_argument('--names', metavar='FILE',
                       help='JSON file of Russian name spellings for the RU button '
                            '(default: $NAMES_FILE or data/names_ru.json)')
    server_options(serve)

    demo = sub.add_parser('demo', help='explore the bundled fictional sample family')
    server_options(demo)

    places = sub.add_parser('places', help='find coordinates for the places in a GEDCOM file',
                            description='Report which places need coordinates and, with --geocode, '
                                        'look them up on OpenStreetMap Nominatim. Only place names '
                                        'are sent: never names, dates, numbers or street addresses.')
    places.add_argument('gedcom', help='path to a GEDCOM (.ged) file')
    places.add_argument('--places', metavar='FILE',
                        help='place lookup JSON to read and update (default: $PLACES_FILE or data/places.json)')
    places.add_argument('--geocode', action='store_true', help='look up places that have no coordinates yet')
    places.add_argument('--limit', type=int, metavar='N', help='look up at most N places this run')
    places.add_argument('--user-agent', metavar='TEXT', dest='agent',
                        help='identify yourself to Nominatim, e.g. "my-tree/1.0 (me@example.com)" '
                             '(or set GEOCODER_USER_AGENT)')

    names = sub.add_parser('names', help="review the Russian spellings of people's names",
                           description='List the given names and surnames that the names file does not '
                                       'cover yet, with a drafted Russian spelling for each. Everything '
                                       'runs locally: no name is sent anywhere. With --write the drafts '
                                       'go into the "auto" section of the file (never over your own '
                                       'entries) so you can correct them there.')
    names.add_argument('gedcom', help='path to a GEDCOM (.ged) file')
    names.add_argument('--names', metavar='FILE',
                       help='names JSON file to read and update (default: $NAMES_FILE or data/names_ru.json)')
    names.add_argument('--write', action='store_true', help='add the drafts to the names file')

    check = sub.add_parser('check', help='list data-quality problems in a GEDCOM file')
    check.add_argument('gedcom', help='path to a GEDCOM (.ged) file')
    check.add_argument('--corrections', metavar='FILE', help='JSON file of data corrections to apply first')
    check.add_argument('--strict', action='store_true', help='exit with status 1 if any problem is found')
    return parser


def _run_server(app, args: argparse.Namespace) -> int:
    from .config import run_options

    env = dict(os.environ)
    if args.host:
        env['HOST'] = args.host
    if args.port:
        env['PORT'] = str(args.port)
    if args.debug:
        env['DEBUG'] = '1'
    opts = run_options(env)
    data = app.family_data
    url_host = 'localhost' if opts['host'] in ('127.0.0.1', '0.0.0.0', '::') else opts['host']
    print(f'Family Tree: {data.total_people} people, {data.total_families} families '
          f'-> http://{url_host}:{opts["port"]}  (Ctrl+C to stop)')
    app.run(**opts)
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    from .app import create_app

    return _run_server(create_app(args.gedcom, places_file=args.places, corrections=args.corrections,
                                  names=args.names), args)


def _cmd_demo(args: argparse.Namespace) -> int:
    from .app import create_app

    print('Showing the bundled sample: a fictional family, not real people.')
    return _run_server(create_app(SAMPLE_GED, places_file=SAMPLE_PLACES, names=SAMPLE_NAMES), args)


def _cmd_places(args: argparse.Namespace) -> int:
    from .places import run_cli

    return run_cli(args.gedcom, args.places, args.geocode, args.limit, args.agent)


def _cmd_names(args: argparse.Namespace) -> int:
    from .config import names_path
    from .gedcom_parser import parse_gedcom
    from .names import NameBook, is_unsure, tokens_to_review, write_auto

    path = args.names or names_path() or os.path.join('data', 'names_ru.json')
    book = NameBook.load(path if os.path.isfile(path) else None)
    individuals, _families = parse_gedcom(args.gedcom)
    todo = tokens_to_review(individuals, book)
    count = sum(len(v) for v in todo.values())
    if not count:
        print('Every name is already covered by the names file.')
        return 0
    print(f'{count} name word(s) not in the names file yet (drafts; * = check the spelling):')
    for kind, label in (('given', 'given names'), ('surnames', 'surnames')):
        for word, ru in sorted(todo[kind].items()):
            print(f'  {label[:-1] if label.endswith("s") else label:<10} {word:<20} {ru}'
                  f'{"  *" if is_unsure(word) else ""}')
    if args.write:
        added = write_auto(path, todo)
        print(f'Added {added} draft(s) to the "auto" section of {path}. '
              'Move an entry to "given" / "surnames" once you have corrected it.')
    else:
        print('Run again with --write to save these drafts, then correct them in the file.')
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    from .corrections import load_corrections
    from .data import load_family

    corrections = load_corrections(args.corrections) if args.corrections else None
    data = load_family(args.gedcom, corrections)
    print(f'{data.total_people} people, {data.total_families} families')
    for line in data.corrections_log:
        print(f'  corrections: {line}')
    errors = [i for i in data.issues if i.severity == 'error']
    print(f'{len(data.issues)} data issue(s): {len(errors)} error(s), {len(data.issues) - len(errors)} warning(s)')
    for issue in data.issues:
        icon = 'x' if issue.severity == 'error' else '!'
        print(f'  [{icon}] {issue.kind}: {issue.name} ({issue.node_id}) - {issue.description}')
    return 1 if (args.strict and data.issues) else 0


_COMMANDS = {'serve': _cmd_serve, 'demo': _cmd_demo, 'places': _cmd_places, 'check': _cmd_check,
             'names': _cmd_names}


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    load_dotenv()                       # a .env file next to where you run the command is honoured
    args = build_parser().parse_args(argv)
    try:
        return _COMMANDS[args.command](args)
    except (FileNotFoundError, ValueError) as exc:     # bad path / bad file: say so, without a traceback
        print(f'family-tree: error: {exc}', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
