import re
from datetime import date
from fractions import Fraction
from typing import NamedTuple, Tuple
from .errors import InputError
from .reader import money
from . import rules
from .tables import Tables


class Result(NamedTuple):
    lines: list[str]
    exit_code: int


def keys(obj: object, required: Tuple[str, ...], optional: Tuple[str, ...] = ()) -> None:
    if not isinstance(obj, dict) or not set(required) <= set(obj) or set(obj) - set(required) - set(optional):
        raise InputError('invalid object keys')


def integer(value: object, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise InputError('invalid integer')
    return value


def cents(value: Fraction) -> Fraction:
    return Fraction(rules.half_up(value * 100), 100)


def fixed(value: Fraction) -> str:
    n = rules.half_up(value * 100)
    return '{}.{:02d}'.format(n // 100, n % 100)


def number(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else fixed(value)


def ym(value: Tuple[int, int]) -> str:
    return '{:04d}-{:02d}'.format(*value)


def evaluate(tables: Tables, worker: object) -> Result:
    keys(worker, ('id', 'birth', 'earnings', 'claim', 'stated'), ('work_earnings',))
    ident = worker['id']
    if not isinstance(ident, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}', ident):
        raise InputError('invalid id')
    birth = worker['birth']
    keys(birth, ('year', 'month', 'day'))
    try:
        birth = date(integer(birth['year'], 1900, 2100), integer(birth['month'], 1, 12), integer(birth['day'], 1, 31))
    except ValueError as exc:
        raise InputError('invalid birth date') from exc
    ages = rules.attainment(birth, tables)
    claim = worker['claim']
    keys(claim, ('year', 'month'))
    claim = (integer(claim['year'], 1991, 2027), integer(claim['month'], 1, 12))
    raw_earnings = worker['earnings']
    if not isinstance(raw_earnings, dict):
        raise InputError('invalid earnings')
    earnings = {}
    for year, value in raw_earnings.items():
        if not isinstance(year, str) or not re.fullmatch(r'[0-9]{4}', year) or not 1951 <= int(year) <= 2027:
            raise InputError('invalid earnings year')
        earnings[int(year)] = money(value)
    stated = worker['stated']
    keys(stated, (), ('aime', 'pia', 'monthly_benefit', 'withheld'))
    values = {k: money(v) for k, v in stated.items()}
    work = worker.get('work_earnings')
    if work is not None:
        keys(work, ('year', 'amount'))
        work = (integer(work['year'], 2000, 2027), money(work['amount']))
    elif 'withheld' in stated:
        raise InputError('withheld requires work earnings')
    lines = []
    errors = False
    def finding(check, severity, message):
        nonlocal errors
        lines.append(f'{ident} {check} {severity}: {message}')
        errors |= severity == 'error'
    a = rules.aime(earnings, ages.eligibility_year, claim[0], tables)
    p = rules.pia_from_aime(a, ages.eligibility_year, claim[0], tables)
    benefit = rules.monthly_benefit(p, birth, claim, tables)[1]
    if 'aime' in values and values['aime'] != a:
        cause = ''
        for variant in ('index-year-off-by-one', 'uncapped-earnings', 'fewer-than-35-years', 'rounded-not-floored'):
            v = rules.aime(earnings, ages.eligibility_year, claim[0], tables, variant)
            if v is not None and v != a and v == values['aime']:
                cause = ' cause=' + variant
                break
        finding('aime', 'error', f"expected {number(a)}, stated {stated['aime']}{cause}")
    unused = sorted(y for y in earnings if y >= claim[0])
    if unused:
        finding('aime', 'info', 'earnings for years at or after the claim year are not used: ' + ','.join(map(str, unused)))
    basis_a = values.get('aime', a)
    pe = rules.pia_from_aime(basis_a, ages.eligibility_year, claim[0], tables)
    if 'pia' in values and values['pia'] != pe:
        comp = rules.pia_from_aime(basis_a, ages.eligibility_year, claim[0], tables, True)
        cause = ' cause=cola-compounded-once' if comp is not None and comp != pe and comp == values['pia'] else ''
        finding('pia', 'error', f"expected {fixed(pe)} from aime {number(basis_a)}, stated {stated['pia']}{cause}")
    if claim < ages.earliest_claim:
        finding('claim-factor', 'error', f'claim month {ym(claim)} is before the first month at age 62 ({ym(ages.earliest_claim)})')
    else:
        if claim > ages.age70:
            finding('claim-factor', 'warn', f'claim month {ym(claim)} is after age 70 ({ym(ages.age70)}); credits stop at age 70')
        basis_p = values.get('pia', pe)
        dime, dollar = rules.monthly_benefit(basis_p, birth, claim, tables)
        if 'monthly_benefit' in values and values['monthly_benefit'] != dollar:
            cause = ' cause=dime-not-dollar' if dime != dollar and values['monthly_benefit'] == dime else ''
            finding('claim-factor', 'error', f"expected {number(dollar)} from pia {fixed(basis_p)}, stated {stated['monthly_benefit']}{cause}")
    w = None
    if work is not None:
        if claim >= ages.nra:
            finding('earnings-test', 'info', 'not applied: claim is at or after normal retirement age')
            w = Fraction(0)
        elif work[0] > ages.nra[0]:
            finding('earnings-test', 'info', f'not applied: work year {work[0]} is after the normal retirement age year {ages.nra[0]}')
            w = Fraction(0)
        else:
            w = rules.withholding(birth, work[0], work[1], tables)
        if 'withheld' in values and values['withheld'] not in (w, cents(w)):
            whole = values['withheld'] in (w // 1, -(-w // 1))
            finding('earnings-test', 'warn' if whole else 'error', f"expected {fixed(w)} (exact {w}), stated {stated['withheld']}" + (' cause=whole-dollar' if whole else ''))
    c, n, seventy = rules.month(claim), rules.month(ages.nra), rules.month(ages.age70)
    lines.append(f'{ident} computed eligibility_year={ages.eligibility_year} nra={ym(ages.nra)} earliest_claim={ym(ages.earliest_claim)} claim={ym(claim)} rf={max(0, n-c)} drc_months={max(0, min(c, seventy)-n)} aime={number(a)} pia={fixed(p)} monthly_benefit={number(benefit) if benefit is not None else "none"} withheld={fixed(w) if w is not None else "none"}')
    return Result(lines, int(errors))
