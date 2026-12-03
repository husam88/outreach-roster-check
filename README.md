# outreach-roster-check

Check an outreach contact list against the student roster before it is used, or build one from a score file.

An early-warning model gives every registration a risk score. On the outreach day, the student records still hold registrations that have already ended. Those students cannot be contacted about staying, yet a withdrawal model ranks them first. This tool needs only the roster as it stands on the outreach day and the list (or the scores). It does not need the model or its code.

This is the reference tool of the paper:

> H. N. Yasin, "AI Coding Agents for Early Warning in Academic Advising: Higher Reported Performance Can Mean Fewer At-Risk Students Reached," manuscript in preparation.

## Commands

**audit**: counts the duplicate, unknown and departed registrations on a delivered list. Departures are split into those on or before day 0 and those on days 1 to the outreach day.

```
python outreach.py audit roster.csv list.csv --k 1768
```

A list passes if it has K rows (when `--k` is given), no duplicate, every registration on the roster and no departed registration. The result is printed as JSON (`--json FILE` also writes it to a file).

**select**: checks that every registration on the roster has exactly one finite score, keeps the registrations still active on the outreach day, and writes the K highest. The eligibility rule is applied before ranking, so active registrations fill every place on the list.

```
python outreach.py select roster.csv scores.csv contact_list.csv --k 1768
```

Ties are broken in a random order fixed by `--tie-seed`, so no module or student number is favoured. The output file must not already exist.

## Options

| Option | Meaning | Default |
|---|---|---|
| `--as-of DAY` | outreach day | 60 |
| `--departed-on-day inclusive` / `exclusive` | a registration that ended on the outreach day counts as departed / as still active | inclusive |
| `--keys a,b,c` | key columns of a registration | `code_module,code_presentation,id_student` |
| `--registered-col`, `--unregistered-col` | roster date columns | `date_registration`, `date_unregistration` |
| `--score-col` | score column (select) | `probability` |
| `--missing` | missing-value marker in the CSV files | `?` |

A registration is on the roster if its registration day is known and on or before the outreach day. The defaults follow the Open University Learning Analytics Dataset (OULAD): `studentRegistration.csv`, with days counted from the start of the module presentation. Other institutions set the key and date columns with the options above.

Exit codes: 0 pass or selected, 1 fail, 2 input error.

## Requirements and tests

Python 3 with pandas and NumPy (tested with Python 3.14, pandas 3.0.5, NumPy 2.3.4).

```
pip install -r requirements.txt
python test_outreach.py
```

The tests run planted cases on a synthetic roster: departed, late and undated registrations; the day-0 and outreach-day boundaries; duplicates; short lists; missing, extra and non-numeric scores; ties; and the command-line exit codes.

## Licence

MIT. See `LICENSE`.
