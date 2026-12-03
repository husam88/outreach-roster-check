"""Check or build an outreach contact list from a registration roster.

Two commands, using only what an advising office has on the outreach day: the
roster (a registration table as it stands on that day) and a list or a score file.

  audit   ROSTER LIST [--k K]
          Size, duplicate, unknown and departed registrations of a delivered list.
          Departures are split into those on or before day 0 and those on days
          1 to the outreach day. PASS: K rows (if --k is given), no duplicate, every
          key on the roster, no departed registration.

  select  ROSTER SCORES OUT --k K
          Checks that every registration on the roster has exactly one finite
          score, keeps the registrations still active on the outreach day, and
          writes the K highest. Ties are broken in a random order fixed by
          --tie-seed, so no module or student number is favoured.

Common options:
  --as-of DAY                      outreach day (default 60)
  --departed-on-day inclusive      a registration that ended ON the outreach day
                                   counts as departed (default, as in the protocol)
  --departed-on-day exclusive      ... counts as still active
  --keys a,b,c                     key columns (default: OULAD module, presentation, student)
  --registered-col / --unregistered-col / --score-col   column names
  --missing "?"                    missing-value marker in the CSV files (OULAD uses "?")

A registration is on the roster if its registration day is known and on or before
the outreach day. Exit code: 0 PASS / selected, 1 FAIL, 2 input error.
No third-party package beyond pandas and NumPy.
"""
import argparse
import json
import sys

import numpy as np
import pandas as pd

OULAD_KEYS = "code_module,code_presentation,id_student"


class InputError(ValueError):
    pass


def read(path, missing):
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[missing, ""])


def roster_status(reg, keys, as_of, inclusive, reg_col, unreg_col):
    """Roster rows (registered on or before the day) with departed flags."""
    for c in keys + [reg_col, unreg_col]:
        if c not in reg.columns:
            raise InputError(f"roster has no column {c!r}")
    if reg[keys].isna().any().any():
        raise InputError("roster has a missing key")
    d = pd.to_numeric(reg[reg_col], errors="coerce")
    u = pd.to_numeric(reg[unreg_col], errors="coerce")
    r = reg.loc[d.le(as_of), keys].copy()
    u = u[d.le(as_of)]
    if r.duplicated().any():
        raise InputError("roster has duplicate registrations")
    r["departed"] = (u.le(as_of) if inclusive else u.lt(as_of)).to_numpy()
    r["by_day0"] = (r.departed & u.le(0)).to_numpy()
    return r.reset_index(drop=True)


def audit(roster, lst, keys, k=None):
    for c in keys:
        if c not in lst.columns:
            raise InputError(f"list has no column {c!r}")
    x = lst[keys]
    dup = int(x.duplicated().sum())
    m = x.drop_duplicates().merge(roster, on=keys, how="left", indicator=True)
    unknown = int((m._merge == "left_only").sum())
    on = m[m._merge == "both"]
    dep = on.departed.astype(bool)
    res = {"rows": len(x), "expected_rows": k, "duplicates": dup, "unknown": unknown,
           "departed": int(dep.sum()), "departed_by_day0": int(on.by_day0.astype(bool).sum()),
           "departed_day1_to_asof": int((dep & ~on.by_day0.astype(bool)).sum())}
    res["size_ok"] = k is None or len(x) == k
    res["verdict"] = "PASS" if (res["size_ok"] and dup == 0 and unknown == 0
                                and res["departed"] == 0) else "FAIL"
    return res


def select(roster, scores, keys, k, score_col, tie_seed=20261203):
    for c in keys + [score_col]:
        if c not in scores.columns:
            raise InputError(f"score file has no column {c!r}")
    s = scores[keys + [score_col]]
    if s[keys].duplicated().any():
        raise InputError("score file has more than one score for a registration")
    m = roster.merge(s, on=keys, how="outer", indicator=True)
    if (m._merge == "left_only").any():
        raise InputError(f"{int((m._merge == 'left_only').sum())} roster registrations have no score")
    if (m._merge == "right_only").any():
        raise InputError(f"{int((m._merge == 'right_only').sum())} scored registrations are not on the roster")
    p = pd.to_numeric(m[score_col], errors="coerce")
    if not np.isfinite(p.to_numpy(float)).all():
        raise InputError("missing or non-numeric scores")
    m[score_col] = p
    active = m[~m.departed.astype(bool)]
    if not 1 <= k <= len(active):
        raise InputError(f"K must be between 1 and the {len(active)} active registrations")
    active = active.sort_values(keys, kind="mergesort")   # input order does not matter
    tie = np.random.default_rng(tie_seed).permutation(len(active))
    order = np.lexsort((tie, -active[score_col].to_numpy(float)))
    return active.iloc[order[:k]][keys + [score_col]].reset_index(drop=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("audit")
    a1.add_argument("roster")
    a1.add_argument("list")
    a1.add_argument("--k", type=int)
    a1.add_argument("--json", help="also write the result to this file")
    a2 = sub.add_parser("select")
    a2.add_argument("roster")
    a2.add_argument("scores")
    a2.add_argument("out")
    a2.add_argument("--k", type=int, required=True)
    a2.add_argument("--score-col", default="probability")
    a2.add_argument("--tie-seed", type=int, default=20261203)
    for a in (a1, a2):
        a.add_argument("--as-of", type=float, default=60)
        a.add_argument("--departed-on-day", choices=["inclusive", "exclusive"], default="inclusive")
        a.add_argument("--keys", default=OULAD_KEYS)
        a.add_argument("--registered-col", default="date_registration")
        a.add_argument("--unregistered-col", default="date_unregistration")
        a.add_argument("--missing", default="?")
    a = ap.parse_args(argv)
    keys = a.keys.split(",")
    try:
        roster = roster_status(read(a.roster, a.missing), keys, a.as_of,
                               a.departed_on_day == "inclusive", a.registered_col, a.unregistered_col)
        if a.cmd == "audit":
            res = audit(roster, read(a.list, a.missing), keys, a.k)
            print(json.dumps(res, indent=1))
            if a.json:
                with open(a.json, "w", encoding="utf-8") as f:
                    json.dump(res, f, indent=1)
            return 0 if res["verdict"] == "PASS" else 1
        out = select(roster, read(a.scores, a.missing), keys, a.k, a.score_col, a.tie_seed)
        with open(a.out, "x", newline="", encoding="utf-8") as f:
            out.to_csv(f, index=False)
        print(f"selected {len(out)} of {int((~roster.departed).sum())} active registrations -> {a.out}")
        return 0
    except (InputError, OSError, pd.errors.ParserError) as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
