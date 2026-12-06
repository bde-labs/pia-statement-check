# pia-statement-check

Catch arithmetic slips in a Social Security retirement estimate (AIME, PIA, claim-month benefit, earnings-test withholding) by recomputing it from SSA's published tables.

[![Checks](https://github.com/bde-labs/pia-statement-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/pia-statement-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline Python 3.9+ checker recomputes synthetic Social Security retirement AIME, PIA, claim-month benefit and earnings-test withholding. It compares supplied values and reports errors, likely causes, warnings and a computed summary. This is arithmetic on synthetic numbers only, not benefits advice and not a claiming-age recommendation.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/pia-statement-check pia-statement-check worker.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/pia-statement-check
pia-statement-check worker.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/pia-statement-check.git && cd pia-statement-check
python3 -B -m pia_statement_check samples/clean.json
python3 -B -m pia_statement_check samples/bad.json
bash check
```

Output for `samples/bad.json` (exit code 1):

```text
slips-2027 aime error: expected 14966, stated 14394 cause=index-year-off-by-one
slips-2027 claim-factor error: expected 3034 from pia 4309.30, stated 3034.40 cause=dime-not-dollar
slips-2027 earnings-test error: expected 7220.00 (exact 7220), stated 7000
slips-2027 computed eligibility_year=2027 nra=2032-06 earliest_claim=2027-07 claim=2027-07 rf=59 drc_months=0 aime=14966 pia=4395.10 monthly_benefit=3094 withheld=7220.00
```

## Run

Run from this directory:

```sh
python3 -B -m pia_statement_check samples/clean.json
python3 -B -m pia_statement_check --tables pia_statement_check/tables.json samples/clean.json
python3 -B -m pia_statement_check --tables tables.json samples/clean.json
bash check
```

The command accepts one or more JSON files. `--tables TABLES` is optional; without it the checker uses the `tables.json` bundled inside the `pia_statement_check` package. The root-level `tables.json` is a byte-identical copy kept so existing `--tables tables.json` commands still work. Findings appear in input order, followed by a computed line for each worker. Exit status is 0 for no errors, 1 for at least one finding marked error, and 2 for invalid input or usage. Input errors go to stderr. Processing stops at the first invalid file.

Each file contains one object with `id`, `birth`, `earnings`, `claim`, and `stated`, and an optional `work_earnings`. The ID is 1–64 ASCII letters, digits, periods, underscores or hyphens. Birth has integer `year`, `month`, `day`; claim has integer `year`, `month`. Earnings maps four-digit year strings to amounts. Stated is an object with any of `aime`, `pia`, `monthly_benefit`, `withheld`. Work earnings is null or an object with integer `year` and `amount`; stated withholding requires work earnings. Amounts must be strings of nonnegative decimal dollars, with at most 12 digits before the decimal and at most two after it, without leading zeros. Other keys, duplicate keys, invalid dates and non-finite numbers are rejected.

Birth dates must produce an eligibility year from 1991 through 2027. Claim years are 1991–2027, earnings years 1951–2027, and work years 2000–2027. The tables use the published values as of 2026-12-01. Earnings in or after the claim year are ignored and reported.

The checker uses the day before birth to determine the age attainment month, eligibility year and normal retirement age row. It caps annual earnings at the contribution and benefit base, indexes earlier earnings using average wages from two years before eligibility, selects the highest 35 years and floors the monthly average. It applies the eligibility-year bend points, floors PIA to a dime and applies each annual cost-of-living adjustment in turn, flooring each result to a dime. It then applies the early retirement reduction or delayed credits through age 70 and floors the benefit to a dollar. Claims before the first eligible month are errors; claims after age 70 receive a warning.

The earnings test uses the lower annual limit before the normal retirement age year and the higher limit in that year. It is not applied when the claim is at or after normal retirement age or the work year is later than that year. A work year before the claim year is still computed. Annual earnings-test rounding and the monthly first-year rule were not checked against SSA; whole-dollar discrepancies produce a warning. Exact fractional withholding and a half-up cent value are displayed.

Special minimum, family maximum, spousal, survivor, disability, windfall and offset rules, January-after credit timing, taxation, Medicare and forecasts are out of scope.

Sources, as of 2026-12-01:

- https://www.ssa.gov/oact/cola/AWI.html
- https://www.ssa.gov/oact/cola/cbb.html
- https://www.ssa.gov/oact/cola/bendpoints.html
- https://www.ssa.gov/oact/cola/colaseries.html
- https://www.ssa.gov/oact/cola/rtea.html
- https://www.ssa.gov/oact/progdata/nra.html
- https://www.ssa.gov/oact/quickcalc/early_late.html
- https://www.ssa.gov/OACT/ProgData/retirebenefit2.html
- https://www.ssa.gov/oact/cola/piaformula.html

## Contributing

Bug reports and new synthetic edge cases (bend-point years, COLA chains, claim-month factors) are welcome. Open an issue at https://github.com/bde-labs/pia-statement-check/issues or start a conversation at https://github.com/bde-labs/pia-statement-check/discussions. Run `bash check` before you send a pull request.
