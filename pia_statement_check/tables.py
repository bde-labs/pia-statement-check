from fractions import Fraction
from os import PathLike
from pathlib import Path
from typing import Tuple, TypedDict, Union
from .errors import InputError
from .reader import money, parse_json_bytes


# Bundled published tables, shipped inside the package so installs can find them.
DEFAULT_TABLES = Path(__file__).with_name('tables.json')


class Tables(TypedDict):
    awi: dict[int, Fraction]
    cbb: dict[int, Fraction]
    bend_points: dict[int, Tuple[Fraction, Fraction]]
    cola: dict[int, Fraction]
    rtea: dict[int, Tuple[Fraction, Fraction]]
    nra: dict[int, Tuple[int, int]]
    drc: dict[int, Fraction]


def validate_tables(obj: object) -> Tables:
    ranges = {'awi': (1951, 2025), 'cbb': (1951, 2027), 'bend_points': (1979, 2027), 'cola': (1975, 2026), 'rtea': (2000, 2027), 'nra': (1929, 1965), 'drc': (1929, 1965)}
    if not isinstance(obj, dict) or set(obj) != set(ranges) | {'as_of'} or obj['as_of'] != '2026-12-01':
        raise InputError('invalid table keys or date')
    result = {}
    for name, (first, last) in ranges.items():
        table = obj[name]
        if not isinstance(table, dict) or list(table) != [str(y) for y in range(first, last + 1)]:
            raise InputError('invalid table years: ' + name)
        converted = {}
        for year, value in table.items():
            if name in ('bend_points', 'rtea', 'nra'):
                if not isinstance(value, list) or len(value) != 2:
                    raise InputError('invalid table pair: ' + name)
                if name == 'nra':
                    if any(type(v) is not int for v in value) or not 62 <= value[0] <= 70 or not 0 <= value[1] <= 11:
                        raise InputError('invalid nra')
                    converted[int(year)] = tuple(value)
                else:
                    converted[int(year)] = tuple(money(v) for v in value)
            else:
                converted[int(year)] = money(value)
        result[name] = converted
    return result


def load_tables(path: Union[str, PathLike]) -> Tables:
    try:
        with open(path, 'rb') as f:
            return validate_tables(parse_json_bytes(f.read()))
    except OSError as exc:
        raise InputError(str(exc)) from exc
