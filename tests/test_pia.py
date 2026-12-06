import copy
import json
from datetime import date
from fractions import Fraction as F
from pathlib import Path
import subprocess
import sys
import unittest

from pia_statement_check import rules
from pia_statement_check.errors import InputError
from pia_statement_check.evaluate import evaluate
from pia_statement_check.reader import parse_json_bytes
from pia_statement_check.tables import load_tables, validate_tables

ROOT = Path(__file__).resolve().parent.parent
T = load_tables(ROOT / 'pia_statement_check' / 'tables.json')


def sample(name):
    return parse_json_bytes((ROOT / 'samples' / (name + '.json')).read_bytes())


def worker(birth=(1965, 6, 15), claim=(2027, 7)):
    return {'id': 'test', 'birth': dict(zip(('year', 'month', 'day'), birth)), 'earnings': {}, 'claim': dict(zip(('year', 'month'), claim)), 'stated': {}}


def cli(*names):
    env = {'PYTHONDONTWRITEBYTECODE': '1'}
    return subprocess.run([sys.executable, '-B', '-m', 'pia_statement_check', '--tables', 'pia_statement_check/tables.json', *('samples/' + n + '.json' for n in names)], cwd=ROOT, env=env, capture_output=True, text=True)


CLEAN = 'max-earner-2027 computed eligibility_year=2027 nra=2032-06 earliest_claim=2027-07 claim=2027-07 rf=59 drc_months=0 aime=14966 pia=4395.10 monthly_benefit=3094 withheld=none\n'
BAD = ('slips-2027 aime error: expected 14966, stated 14394 cause=index-year-off-by-one\n'
       'slips-2027 claim-factor error: expected 3034 from pia 4309.30, stated 3034.40 cause=dime-not-dollar\n'
       'slips-2027 earnings-test error: expected 7220.00 (exact 7220), stated 7000\n'
       'slips-2027 computed eligibility_year=2027 nra=2032-06 earliest_claim=2027-07 claim=2027-07 rf=59 drc_months=0 aime=14966 pia=4395.10 monthly_benefit=3094 withheld=7220.00\n')
COLA = ('cola-2022 pia error: expected 4111.30 from aime 11430, stated 4111.60 cause=cola-compounded-once\n'
        'cola-2022 computed eligibility_year=2022 nra=2027-03 earliest_claim=2022-04 claim=2027-03 rf=0 drc_months=0 aime=11430 pia=4111.30 monthly_benefit=4111 withheld=none\n')


class PiaTests(unittest.TestCase):
    def test_ssa_case_a(self):
        p = rules.pia_from_aime(F(6072), 2027, 2027, T)
        self.assertEqual(p, F('2720.20'))
        self.assertEqual(rules.monthly_benefit(p, date(1965, 1, 2), (2027, 1), T), (F('1904.1'), 1904))

    def test_ssa_case_b_cola_one_at_a_time(self):
        self.assertEqual([rules.pia_from_aime(F(11843), 2022, c, T) for c in range(2022, 2028)], list(map(F, ['3419.60','3717.10','3836.00','3931.90','4041.90','4187.40'])))
        self.assertEqual(rules.pia_from_aime(F(11843), 2022, 2027, T, True), F('4187.50'))
        self.assertEqual(rules.monthly_benefit(F('4187.40'), date(1960, 3, 15), (2027, 3), T)[1], 4187)
        w = worker((1960, 3, 15), (2027, 3)); w['id'] = 'case-b'; w['stated'] = {'aime': '11843', 'pia': '4187.50'}
        result = evaluate(T, w)
        self.assertEqual(result.exit_code, 1)
        self.assertEqual(result.lines, ['case-b aime error: expected 0, stated 11843', 'case-b pia error: expected 4187.40 from aime 11843, stated 4187.50 cause=cola-compounded-once', 'case-b computed eligibility_year=2022 nra=2027-03 earliest_claim=2022-04 claim=2027-03 rf=0 drc_months=0 aime=0 pia=0.00 monthly_benefit=0 withheld=none'])

    def test_max_earner_2027(self):
        e = {y: T['cbb'][y] for y in range(1987, 2027)}
        self.assertEqual(rules.aime(e, 2027, 2027, T), 14966)
        self.assertEqual(rules.aime(e, 2027, 2027, T, 'index-year-off-by-one'), 14394)
        self.assertEqual(rules.pia_from_aime(F(14966), 2027, 2027, T), F('4395.10'))
        self.assertEqual('\n'.join(evaluate(T, sample('bad')).lines) + '\n', BAD)

    def test_bend_points_from_awi_all_years(self):
        for y in range(1979, 2028):
            self.assertEqual(rules.bend_points_from_awi(y, T), T['bend_points'][y])

    def test_ssa_pia_2609_80_at_62_is_1826(self):
        self.assertEqual(rules.monthly_benefit(F('2609.80'), date(1965, 1, 2), (2027, 1), T), (F('1826.8'), 1826))

    def test_ssa_pia_4152_40_at_nra_66_10_is_4152(self):
        self.assertEqual(rules.attainment(date(1959, 5, 10), T).nra, (2026, 3))
        self.assertEqual(rules.monthly_benefit(F('4152.40'), date(1959, 5, 10), (2026, 3), T)[1], 4152)

    def test_reduction_boundaries(self):
        self.assertEqual([rules.monthly_benefit(F(100), date(1965, 1, 2), c, T)[0] for c in [(2031,12),(2029,1),(2028,12),(2027,1)]], list(map(F, ['99.4','80','79.5','70'])))

    def test_delayed_credit_36_months(self):
        self.assertEqual(rules.monthly_benefit(F('4187.40'), date(1960,3,15), (2030,3), T), (F('5192.30'), 5192))

    def test_after_70_warn_and_42_credits(self):
        self.assertEqual(rules.monthly_benefit(F(3000), date(1957,3,15), (2027,4), T), (3840, 3840))
        w = worker((1957,3,15), (2027,4)); w['id'] = 'old'; w['stated'] = {'monthly_benefit': '0'}
        r = evaluate(T, w)
        self.assertEqual(r.exit_code, 0)
        self.assertEqual(r.lines, ['old claim-factor warn: claim month 2027-04 is after age 70 (2027-03); credits stop at age 70', 'old computed eligibility_year=2019 nra=2023-09 earliest_claim=2019-04 claim=2027-04 rf=0 drc_months=42 aime=0 pia=0.00 monthly_benefit=0 withheld=none'])

    def test_earnings_test_2027(self):
        self.assertEqual(rules.withholding(date(1965,6,15), 2027, F(40000), T), 7220)
        self.assertEqual(rules.withholding(date(1960,3,15), 2027, F(80000), T), F(12080,3))
        self.assertIsNone(rules.withholding(date(1960,3,15), 2028, F(80000), T))
        w = worker((1960,3,15), (2026,3)); w['id'] = 'late'; w['work_earnings'] = {'year': 2027, 'amount': '80000'}
        for value, severity in [('4026.67', None), ('4027','warn'), ('4026','warn'), ('4026.6','error')]:
            w['stated'] = {'withheld': value}; r = evaluate(T, w)
            self.assertEqual(r.exit_code, int(severity == 'error'))
            expected = []
            if severity:
                expected.append(f'late earnings-test {severity}: expected 4026.67 (exact 12080/3), stated {value}' + (' cause=whole-dollar' if severity == 'warn' else ''))
            expected.append('late computed eligibility_year=2022 nra=2027-03 earliest_claim=2022-04 claim=2026-03 rf=12 drc_months=0 aime=0 pia=0.00 monthly_benefit=0 withheld=4026.67')
            self.assertEqual(r.lines, expected)

    def test_earnings_test_not_applied(self):
        w = worker((1960,3,15), (2027,3)); w['id'] = 'na'; w['work_earnings'] = {'year':2027, 'amount':'80000'}
        for value, code in [('500',1), ('0',0)]:
            w['stated'] = {'withheld':value}; r = evaluate(T,w)
            self.assertEqual(r.exit_code, code)
            expected = ['na earnings-test info: not applied: claim is at or after normal retirement age']
            if code: expected.append('na earnings-test error: expected 0.00 (exact 0), stated 500')
            expected.append('na computed eligibility_year=2022 nra=2027-03 earliest_claim=2022-04 claim=2027-03 rf=0 drc_months=0 aime=0 pia=0.00 monthly_benefit=0 withheld=0.00')
            self.assertEqual(r.lines, expected)

    def test_nra_table_and_jan_1_rule(self):
        with self.assertRaises(InputError):
            rules.attainment(date.min, T)
        for y, value in [(1937,(65,0)),(1938,(65,2)),(1942,(65,10)),(1943,(66,0)),(1954,(66,0)),(1955,(66,2)),(1959,(66,10)),(1960,(67,0))]: self.assertEqual(T['nra'][y], value)
        a = rules.attainment(date(1960,1,1), T)
        self.assertEqual((a.eligibility_year,a.row_year,a.nra,a.earliest_claim), (2021,1959,(2026,10),(2022,1)))
        for day, expected in [(1,(2027,2)),(2,(2027,2)),(3,(2027,3))]: self.assertEqual(rules.attainment(date(1965,2,day),T).earliest_claim, expected)

    def test_claim_before_62_error(self):
        w = sample('clean'); w['id'] = 'early'; w['claim']['month'] = 6; w['stated'] = {}
        r = evaluate(T,w)
        self.assertEqual(r.lines, ['early claim-factor error: claim month 2027-06 is before the first month at age 62 (2027-07)', 'early computed eligibility_year=2027 nra=2032-06 earliest_claim=2027-07 claim=2027-06 rf=60 drc_months=0 aime=14966 pia=4395.10 monthly_benefit=none withheld=none'])
        self.assertEqual(r.exit_code, 1)

    def test_aime_cause_codes(self):
        for earnings, stated, expected in [(dict(sample('clean')['earnings'], **{'2026':'300000','2027':'1000'}),'15241',['test aime error: expected 14966, stated 15241 cause=uncapped-earnings', 'test aime info: earnings for years at or after the claim year are not used: 2027']), ({str(y):'50000' for y in range(2000,2020)},'7399',['test aime error: expected 4228, stated 7399 cause=fewer-than-35-years']), ({'2026':'630'},'2',['test aime error: expected 1, stated 2 cause=rounded-not-floored']), (sample('clean')['earnings'],'14000',['test aime error: expected 14966, stated 14000'])]:
            w = worker(); w['earnings'] = earnings; w['stated'] = {'aime': stated}; lines = evaluate(T,w).lines
            self.assertEqual(lines[:-1], expected)

    def test_input_errors(self):
        invalid = []
        for mutate in [lambda w: w['birth'].update(year=True), lambda w: w.update(extra=1), lambda w: w['stated'].update(extra='1'), lambda w: w.pop('claim'), lambda w: w['birth'].update(year=2023,month=2,day=29), lambda w: w['birth'].update(year=1966), lambda w: w['claim'].update(year=2028), lambda w: w['earnings'].update({'1950':'1'}), lambda w: w.update(work_earnings={'year':1999,'amount':'1'}), lambda w: w['stated'].update(withheld='1')]:
            w = worker(); mutate(w); invalid.append(w)
        for value in [1, 1.2, '1.234', '01']:
            w = worker(); w['stated'] = {'aime':value}; invalid.append(w)
        for w in invalid:
            with self.assertRaises(InputError): evaluate(T, parse_json_bytes(json.dumps(w).encode()))
        for data in [b'{"x":1,"x":2}', b'NaN', b'\xff', b'[' * 2000 + b']' * 2000]:
            with self.assertRaises(InputError): parse_json_bytes(data)
        r = subprocess.run([sys.executable, '-B', '-m', 'pia_statement_check', '--tables', 'pia_statement_check/tables.json', '/dev/stdin'], cwd=ROOT, env={'PYTHONDONTWRITEBYTECODE': '1'}, input='[' * 2000 + ']' * 2000, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (2, ''))
        self.assertTrue(r.stderr.startswith('input error: /dev/stdin:'))

    def test_json_nesting_limit(self):
        self.assertEqual(parse_json_bytes(b'[' * 100 + b']' * 100), eval('[' * 100 + ']' * 100))
        self.assertEqual(parse_json_bytes(b'{"a": "[[[\\"[[["}'), {'a': '[[["[[['})
        with self.assertRaises(InputError): parse_json_bytes(b'[' * 101 + b']' * 101)

    def test_tables_validation(self):
        raw = parse_json_bytes((ROOT/'pia_statement_check'/'tables.json').read_bytes())
        for mutate in [lambda o: o['awi'].pop('1951'), lambda o: o.update(extra={}), lambda o: o.update(as_of='x'), lambda o: o['awi'].update({'1951':1.0})]:
            obj = copy.deepcopy(raw); mutate(obj)
            with self.assertRaises(InputError): validate_tables(obj)
        raw['awi']['1977'] = '0'
        zero_awi = validate_tables(raw)
        with self.assertRaises(InputError): rules.bend_points_from_awi(2027, zero_awi)
        w = worker(); w['earnings'] = {'1977': '100'}
        with self.assertRaises(InputError): evaluate(zero_awi, w)

    def test_float_input_exit_2(self):
        r = cli('float-money'); self.assertEqual((r.returncode, r.stdout), (2, '')); self.assertTrue(r.stderr.startswith('input error: samples/float-money.json:'))

    def test_cli_default_tables_is_bundled(self):
        env = {'PYTHONDONTWRITEBYTECODE': '1'}
        r = subprocess.run([sys.executable, '-B', '-m', 'pia_statement_check', 'samples/clean.json'], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, CLEAN, ''))

    def test_cli_legacy_root_tables_path(self):
        self.assertEqual((ROOT / 'tables.json').read_bytes(), (ROOT / 'pia_statement_check' / 'tables.json').read_bytes())
        env = {'PYTHONDONTWRITEBYTECODE': '1'}
        r = subprocess.run([sys.executable, '-B', '-m', 'pia_statement_check', '--tables', 'tables.json', 'samples/clean.json'], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, CLEAN, ''))

    def test_cli_clean_sample_exit_0(self):
        r = cli('clean'); self.assertEqual((r.returncode,r.stdout), (0,CLEAN))

    def test_cli_bad_sample_exit_1(self):
        for names, output in [(('bad',),BAD), (('cola',),COLA), (('clean','bad','cola'),CLEAN+BAD+COLA)]:
            r = cli(*names); self.assertEqual((r.returncode,r.stdout), (1,output))
