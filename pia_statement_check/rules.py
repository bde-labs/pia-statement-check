from datetime import date, timedelta
from fractions import Fraction
from typing import NamedTuple, Optional, Tuple
from .tables import Tables
from .errors import InputError


class Ages(NamedTuple):
    eligibility_year: int
    row_year: int
    nra: Tuple[int, int]
    earliest_claim: Tuple[int, int]
    age70: Tuple[int, int]


def month(value: Tuple[int, int]) -> int:
    return value[0] * 12 + value[1] - 1


def year_month(value: int) -> Tuple[int, int]:
    return (value // 12, value % 12 + 1)


def attainment(birth: date, tables: Tables) -> Ages:
    try:
        d = birth - timedelta(days=1)
    except OverflowError as exc:
        raise InputError('eligibility year outside supported range') from exc
    eligibility = d.year + 62
    if not 1991 <= eligibility <= 2027:
        raise InputError('eligibility year outside supported range')
    base = month((d.year, d.month))
    years, months = tables['nra'][d.year]
    return Ages(eligibility, d.year, year_month(base + 12 * years + months), year_month(base + (744 if birth.day == 2 else 745)), year_month(base + 840))


def floor_dime(value: Fraction) -> Fraction:
    return Fraction(value * 10 // 1, 10)


def half_up(value: Fraction) -> int:
    return (value + Fraction(1, 2)) // 1


def aime(earnings: dict[int, Fraction], eligibility_year: int, claim_year: int,
         tables: Tables, variant: Optional[str] = None) -> Optional[Fraction]:
    index = eligibility_year - (3 if variant == 'index-year-off-by-one' else 2)
    values = []
    for year, amount in earnings.items():
        if year >= claim_year:
            continue
        if variant != 'uncapped-earnings':
            amount = min(amount, tables['cbb'][year])
        if year < index:
            if tables['awi'][year] == 0:
                raise InputError('zero AWI divisor')
            amount *= tables['awi'][index] / tables['awi'][year]
        values.append(amount)
    values.sort(reverse=True)
    if variant == 'fewer-than-35-years':
        positive = [v for v in values if v > 0]
        if not 1 <= len(positive) <= 34:
            return None
        return Fraction(sum(positive) // (12 * len(positive)))
    value = Fraction(sum(values[:35]), 420)
    return Fraction(half_up(value) if variant == 'rounded-not-floored' else value // 1)


def bend_points_from_awi(year: int, tables: Tables) -> Tuple[int, int]:
    if tables['awi'][1977] == 0:
        raise InputError('zero AWI divisor')
    ratio = tables['awi'][year - 2] / tables['awi'][1977]
    return half_up(180 * ratio), half_up(1085 * ratio)


def pia_from_aime(aime: Fraction, eligibility_year: int, claim_year: int,
                  tables: Tables, compounded_once: bool = False) -> Optional[Fraction]:
    b1, b2 = tables['bend_points'][eligibility_year]
    p = floor_dime(Fraction(9, 10) * min(aime, b1) + Fraction(32, 100) * max(0, min(aime, b2) - b1) + Fraction(15, 100) * max(0, aime - b2))
    years = range(eligibility_year, claim_year)
    if compounded_once and len(years) < 2:
        return None
    for y in years:
        p *= 1 + tables['cola'][y] / 100
        if not compounded_once:
            p = floor_dime(p)
    return floor_dime(p)


def monthly_benefit(pia: Fraction, birth: date, claim: Tuple[int, int],
                    tables: Tables) -> Tuple[Optional[Fraction], Optional[Fraction]]:
    ages = attainment(birth, tables)
    c, n, seventy = month(claim), month(ages.nra), month(ages.age70)
    if c < month(ages.earliest_claim):
        return None, None
    if c < n:
        rf = n - c
        p = floor_dime(pia * Fraction(180 - rf, 180) if rf <= 36 else pia * Fraction(192 - (rf - 36), 240))
    else:
        p = pia + floor_dime(pia * (min(c, seventy) - n) * tables['drc'][ages.row_year] / 1200)
    return p, Fraction(p // 1)


def withholding(birth: date, work_year: int, amount: Fraction,
                tables: Tables) -> Optional[Fraction]:
    nra_year = attainment(birth, tables).nra[0]
    if work_year > nra_year:
        return None
    limit = tables['rtea'][work_year][0 if work_year < nra_year else 1]
    return max(Fraction(0), (amount - limit) / (2 if work_year < nra_year else 3))
