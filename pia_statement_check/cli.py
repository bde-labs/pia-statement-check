import argparse
import sys
from .errors import InputError
from .reader import parse_json_bytes
from .tables import DEFAULT_TABLES, load_tables
from .evaluate import evaluate


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--tables', default=str(DEFAULT_TABLES), help='tables JSON (default: the bundled tables.json)')
    parser.add_argument('files', nargs='+')
    args = parser.parse_args(argv)
    try:
        tables = load_tables(args.tables)
    except InputError as exc:
        print(f'input error: {args.tables}: {exc}', file=sys.stderr)
        return 2
    code = 0
    for path in args.files:
        try:
            with open(path, 'rb') as f:
                worker = parse_json_bytes(f.read())
            result = evaluate(tables, worker)
        except (InputError, OSError) as exc:
            print(f'input error: {path}: {exc}', file=sys.stderr)
            return 2
        print('\n'.join(result.lines))
        code = max(code, result.exit_code)
    return code


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
