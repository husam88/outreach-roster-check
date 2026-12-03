"""Planted cases for outreach.py on a synthetic roster. Run: python -I test_outreach.py"""
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout, redirect_stderr

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outreach as o  # noqa: E402

K = o.OULAD_KEYS.split(",")
REG = pd.DataFrame({
    "code_module": ["AAA"] * 8,
    "code_presentation": ["2014J"] * 8,
    "id_student": [f"S{i}" for i in range(8)],
    #                S0   S1   S2   S3   S4    S5   S6    S7
    "date_registration": ["-30", "-10", "0", "5", "-20", "70", "?", "-5"],
    "date_unregistration": ["?", "-3", "60", "30", "?", "?", "?", "61"],
})
# on roster (registered <= 60): S0 S1 S2 S3 S4 S7 ; S5 late, S6 no date
# departed (inclusive): S1 (day -3, by day 0), S2 (day 60), S3 (day 30)


def roster(inclusive=True):
    return o.roster_status(REG.replace("?", pd.NA), K, 60, inclusive,
                           "date_registration", "date_unregistration")


def lst(ids):
    return pd.DataFrame({"code_module": "AAA", "code_presentation": "2014J", "id_student": ids})


def check(name, got, want):
    assert got == want, f"{name}: got {got}, want {want}"
    print("ok ", name)


r = roster()
check("roster size", len(r), 6)
check("departed inclusive", sorted(r[r.departed].id_student), ["S1", "S2", "S3"])
check("departed exclusive", sorted(roster(False).query("departed").id_student), ["S1", "S3"])
check("by day 0", sorted(r[r.by_day0].id_student), ["S1"])

a = o.audit(r, lst(["S0", "S4", "S7"]), K, 3)
check("clean list passes", (a["verdict"], a["departed"]), ("PASS", 0))
a = o.audit(r, lst(["S0", "S1", "S3"]), K, 3)
check("departed split", (a["verdict"], a["departed"], a["departed_by_day0"], a["departed_day1_to_asof"]),
      ("FAIL", 2, 1, 1))
a = o.audit(r, lst(["S0", "S2", "S4"]), K, 3)
check("day-60 leaver fails inclusive", (a["verdict"], a["departed_day1_to_asof"]), ("FAIL", 1))
a = o.audit(roster(False), lst(["S0", "S2", "S4"]), K, 3)
check("day-60 leaver passes exclusive", a["verdict"], "PASS")
a = o.audit(r, lst(["S0", "S0", "S4"]), K, 3)
check("duplicate fails", (a["verdict"], a["duplicates"]), ("FAIL", 1))
a = o.audit(r, lst(["S0", "S5", "S4"]), K, 3)
check("late registration unknown", (a["verdict"], a["unknown"]), ("FAIL", 1))
a = o.audit(r, lst(["S0", "S6", "S9"]), K, 3)
check("undated and absent unknown", a["unknown"], 2)
a = o.audit(r, lst(["S0", "S4"]), K, 3)
check("short list fails", (a["verdict"], a["size_ok"]), ("FAIL", False))
a = o.audit(r, lst(["S0", "S4"]), K)
check("no K given: size not checked", a["verdict"], "PASS")

sc = lst(["S0", "S1", "S2", "S3", "S4", "S7"]).assign(probability=[0.2, 0.99, 0.9, 0.8, 0.5, 0.5])
sel = o.select(r, sc, K, 2, "probability")
check("select skips departed", sorted(sel.id_student), ["S4", "S7"])
sel1 = o.select(r, sc, K, 1, "probability")
check("tie broken among tied only, reproducibly", (sel1.id_student[0] in ("S4", "S7"),
      list(o.select(r, sc.sample(frac=1, random_state=3), K, 1, "probability").id_student)), (True, list(sel1.id_student)))
check("select exclusive keeps day-60 leaver", list(o.select(roster(False), sc, K, 1, "probability").id_student), ["S2"])
for name, bad in [("missing score", sc.iloc[1:]),
                  ("extra registration", pd.concat([sc, lst(["S5"]).assign(probability=0.1)])),
                  ("duplicate score", pd.concat([sc, sc.iloc[:1]])),
                  ("non-numeric score", sc.assign(probability=["x", 1, 1, 1, 1, 1]))]:
    try:
        o.select(r, bad, K, 2, "probability")
        raise AssertionError(f"{name}: no error")
    except o.InputError:
        print("ok ", name, "rejected")
try:
    o.select(r, sc, K, 4, "probability")
    raise AssertionError("K too large: no error")
except o.InputError:
    print("ok  K larger than active rejected")

# command line, end to end
with tempfile.TemporaryDirectory() as t:
    REG.to_csv(f"{t}/reg.csv", index=False)
    lst(["S0", "S4", "S7"]).to_csv(f"{t}/good.csv", index=False)
    lst(["S0", "S1", "S7"]).to_csv(f"{t}/bad.csv", index=False)
    sc.to_csv(f"{t}/sc.csv", index=False)
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        codes = (o.main(["audit", f"{t}/reg.csv", f"{t}/good.csv", "--k", "3"]),
                 o.main(["audit", f"{t}/reg.csv", f"{t}/bad.csv", "--k", "3"]),
                 o.main(["select", f"{t}/reg.csv", f"{t}/sc.csv", f"{t}/out.csv", "--k", "3"]),
                 o.main(["audit", f"{t}/reg.csv", f"{t}/out.csv", "--k", "3"]),
                 o.main(["audit", f"{t}/reg.csv", f"{t}/missing.csv"]))
    check("CLI exit codes", codes, (0, 1, 0, 0, 2))
print("all planted cases as expected")
