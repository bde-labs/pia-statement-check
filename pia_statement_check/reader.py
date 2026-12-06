import json
import re
from fractions import Fraction
from .errors import InputError


def money(value: object) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9][0-9]{0,11})(\.[0-9]{1,2})?', value):
        raise InputError('invalid money')
    return Fraction(value)


MAX_DEPTH = 100


def _too_deep(text: str) -> bool:
    """True when arrays/objects nest deeper than MAX_DEPTH (strings are skipped)."""
    depth = 0
    in_string = escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == '\\':
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in '[{':
            depth += 1
            if depth > MAX_DEPTH:
                return True
        elif ch in ']}':
            depth -= 1
    return False


def parse_json_bytes(data: bytes) -> object:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise InputError('duplicate key: ' + key)
            result[key] = value
        return result

    def constant(value):
        raise InputError('invalid constant: ' + value)
    try:
        text = data.decode('utf-8')
        if _too_deep(text):
            raise ValueError('nesting too deep')
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise InputError('invalid JSON or UTF-8') from exc
