"""PUMS-BENCH: deterministic answers to the 38 ACS PUMS (Texas) questions.

Usage:
    python download_data.py     # fetch Census files into ./data and verify checksums
    python solve.py             # writes submission.csv (and answers_detail.csv)

All arithmetic that feeds a rounding step is done exactly (Python ints /
fractions.Fraction / decimal.Decimal) so that "round half away from zero"
is applied to the true value, not a float approximation.
"""
from __future__ import annotations

import math
import sys
import zipfile
from decimal import ROUND_HALF_UP, Decimal, getcontext
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

getcontext().prec = 60
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
QUESTIONS = ROOT / "comp" / "questions.csv"

PREPL = [f"PWGTP{i}" for i in range(1, 81)]
HREPL = [f"WGTP{i}" for i in range(1, 81)]


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def read_pums(year: int, kind: str, usecols=None) -> pd.DataFrame:
    """kind = 'p' (person) or 'h' (household)."""
    zpath = DATA / str(year) / f"csv_{kind}tx.zip"
    member = f"psam_{kind}48.csv"
    with zipfile.ZipFile(zpath) as z:
        with z.open(member) as f:
            df = pd.read_csv(f, usecols=usecols, dtype={"SERIALNO": str}, low_memory=False)
    return df


def as_int(s: pd.Series) -> pd.Series:
    """Nullable integer column (blanks stay <NA>)."""
    return s.astype("Int64")


# --------------------------------------------------------------------------
# Exact statistics
# --------------------------------------------------------------------------
def wsum(w) -> int:
    return int(np.asarray(w, dtype=np.int64).sum())


def wmedian_q(values, weights, num: int = 1, den: int = 2):
    """Smallest v such that sum(w[x<=v]) >= (num/den) * sum(w).

    Exact integer comparison; works with negative weights (cumulative sums
    need not be monotone - we take the first distinct value meeting the test).
    """
    v = np.asarray(values, dtype=np.int64)
    w = np.asarray(weights, dtype=np.int64)
    total = int(w.sum())
    order = np.argsort(v, kind="stable")
    v, w = v[order], w[order]
    uniq, start = np.unique(v, return_index=True)
    grp = np.add.reduceat(w, start)
    cum = np.cumsum(grp)
    ok = cum * den >= total * num
    idx = int(np.argmax(ok))
    if not ok[idx]:
        raise ValueError("no value satisfies quantile condition")
    return int(uniq[idx])


def wmean_frac(values, weights) -> Fraction:
    v = np.asarray(values, dtype=object)
    w = np.asarray(weights, dtype=object)
    return Fraction(int((v * w).sum()), int(w.sum()))


def to_dec(x) -> Decimal:
    if isinstance(x, Fraction):
        return Decimal(x.numerator) / Decimal(x.denominator)
    if isinstance(x, float):
        return Decimal(repr(x))
    return Decimal(x)


def round_half_away(x, places: int) -> Decimal:
    d = to_dec(x)
    q = Decimal(1).scaleb(-places)
    r = abs(d).quantize(q, rounding=ROUND_HALF_UP)
    return -r if d < 0 else r


def fmt(x, kind: str) -> str:
    if kind == "integer":
        r = round_half_away(x, 0)
        return str(int(r))
    if kind == "decimal2":
        return f"{round_half_away(x, 2):.2f}"
    if kind == "percent1":
        return f"{round_half_away(x, 1):.1f}"
    raise ValueError(kind)


def sdr_se(full, reps) -> Decimal:
    """SE = sqrt(4/80 * sum (X_r - X)^2), evaluated with Decimal."""
    X = to_dec(full)
    ss = sum((to_dec(r) - X) ** 2 for r in reps)
    return (Decimal(4) / Decimal(80) * ss).sqrt()


def single_factor(series: pd.Series, name: str) -> int:
    u = series.dropna().unique()
    if len(u) != 1:
        raise ValueError(f"{name} is not constant in file: {u[:10]}")
    return int(u[0])


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main() -> None:
    p_cols = ["SERIALNO", "SPORDER", "AGEP", "SEX", "ESR", "WAGP", "SCHL",
              "ADJINC", "PWGTP"] + PREPL
    h_cols = ["SERIALNO", "TYPEHUGQ", "NP", "TEN", "HINCP", "GRNTP", "VALP",
              "ADJINC", "ADJHSG", "WGTP"] + HREPL

    print("loading 2024 ...", file=sys.stderr)
    p = read_pums(2024, "p", p_cols)
    h = read_pums(2024, "h", h_cols)
    print("loading 2023 ...", file=sys.stderr)
    p23 = read_pums(2023, "p", ["SERIALNO", "AGEP", "PWGTP"])
    h23 = read_pums(2023, "h", ["SERIALNO", "TYPEHUGQ", "NP", "TEN", "HINCP",
                                 "ADJINC", "WGTP"])

    for df in (p, h, p23, h23):
        for c in df.columns:
            if c != "SERIALNO":
                df[c] = as_int(df[c])

    ADJINC = single_factor(h["ADJINC"], "ADJINC(h24)")
    assert ADJINC == single_factor(p["ADJINC"], "ADJINC(p24)")
    ADJHSG = single_factor(h["ADJHSG"], "ADJHSG(h24)")
    ADJINC23 = single_factor(h23["ADJINC"], "ADJINC(h23)")
    print(f"ADJINC24={ADJINC} ADJHSG24={ADJHSG} ADJINC23={ADJINC23}", file=sys.stderr)
    adj = Fraction(ADJINC, 1_000_000)
    adjh = Fraction(ADJHSG, 1_000_000)
    adj23 = Fraction(ADJINC23, 1_000_000)

    # Universes ------------------------------------------------------------
    occ = (h["TYPEHUGQ"] == 1) & (h["NP"] >= 1)
    occ = occ.fillna(False)
    hocc = h[occ]
    renter = hocc[hocc["TEN"] == 3]
    emp = p[p["ESR"].isin([1, 2])]

    # person <-> household join
    hp = p.merge(h[["SERIALNO", "TYPEHUGQ", "NP", "TEN", "HINCP"]],
                 on="SERIALNO", how="left", validate="many_to_one")
    assert hp["TYPEHUGQ"].notna().all(), "unmatched person records"
    hp_occ = hp[((hp["TYPEHUGQ"] == 1) & (hp["NP"] >= 1)).fillna(False)]

    householders = p[p["SPORDER"] == 1][["SERIALNO", "AGEP", "SEX"]]
    hh = hocc.merge(householders, on="SERIALNO", how="left", validate="one_to_one")
    assert hh["AGEP"].notna().all(), "occupied unit without householder"

    A = {}
    A["q001"] = len(p)
    A["q002"] = int((p["AGEP"] >= 65).sum())
    A["q003"] = int((h["TYPEHUGQ"] == 1).sum())
    A["q004"] = int((p["SEX"] == 2).sum())
    A["q005"] = int((p["ESR"] == 3).fillna(False).sum())
    A["q006"] = int(((h["TYPEHUGQ"] == 1) & (h["NP"] == 0)).sum())

    old = p[p["AGEP"] >= 65]
    A["q007"] = wsum(old["PWGTP"])
    A["q008"] = wsum(renter["WGTP"])
    A["q009"] = wmean_frac(p["AGEP"], p["PWGTP"])
    A["q010"] = wmean_frac(emp["WAGP"], emp["PWGTP"]) * adj
    A["q011"] = wmedian_q(p["AGEP"], p["PWGTP"])
    emp_pos = emp[emp["WAGP"] > 0]
    A["q012"] = wmedian_q(emp_pos["WAGP"], emp_pos["PWGTP"]) * adj
    med_h24 = wmedian_q(hocc["HINCP"], hocc["WGTP"])
    A["q013"] = med_h24 * adj
    A["q014"] = wmedian_q(p["AGEP"], p["PWGTP"], 3, 4)
    A["q015"] = wmean_frac(hocc["NP"], hocc["WGTP"])
    A["q016"] = Fraction(100 * wsum(p.loc[p["AGEP"] < 18, "PWGTP"]), wsum(p["PWGTP"]))
    a25 = p[p["AGEP"] >= 25]
    ba = (a25["SCHL"] >= 21).fillna(False)
    A["q017"] = Fraction(100 * wsum(a25.loc[ba, "PWGTP"]), wsum(a25["PWGTP"]))

    A["q018"] = wsum(hp_occ.loc[hp_occ["TEN"] == 3, "PWGTP"])
    A["q019"] = wmedian_q(hp_occ["HINCP"], hp_occ["PWGTP"]) * adj
    A["q020"] = wmean_frac(hp_occ["NP"], hp_occ["PWGTP"])
    A["q021"] = wsum(hh.loc[hh["SEX"] == 2, "WGTP"])
    A["q022"] = wmedian_q(hh["AGEP"], hh["WGTP"])
    has65 = set(p.loc[p["AGEP"] >= 65, "SERIALNO"])
    A["q023"] = wsum(hocc.loc[hocc["SERIALNO"].isin(has65), "WGTP"])
    A["q024"] = wsum(hp.loc[hp["TYPEHUGQ"].isin([2, 3]), "PWGTP"])
    own = hp_occ["TEN"].isin([1, 2]).fillna(False)
    A["q025"] = Fraction(100 * wsum(hp_occ.loc[own, "PWGTP"]), wsum(hp_occ["PWGTP"]))
    hh65 = hh[hh["AGEP"] >= 65]
    A["q026"] = wmedian_q(hh65["HINCP"], hh65["WGTP"]) * adj
    gr = hocc[hocc["GRNTP"].notna()]
    A["q027"] = wmedian_q(gr["GRNTP"], gr["WGTP"]) * adjh
    va = hocc[hocc["TEN"].isin([1, 2]).fillna(False) & hocc["VALP"].notna()]
    A["q028"] = wmedian_q(va["VALP"], va["WGTP"]) * adjh

    # cross-year ------------------------------------------------------------
    A["q029"] = wmedian_q(p23["AGEP"], p23["PWGTP"])
    A["q030"] = wsum(p["PWGTP"]) - wsum(p23["PWGTP"])
    hocc23 = h23[((h23["TYPEHUGQ"] == 1) & (h23["NP"] >= 1)).fillna(False)]
    med23_adj = wmedian_q(hocc23["HINCP"], hocc23["WGTP"]) * adj23
    A["q031"] = med23_adj
    med24_adj = med_h24 * adj
    A["q032"] = 100 * (med24_adj - med23_adj) / med23_adj
    A["q033"] = wsum(renter["WGTP"]) - wsum(hocc23.loc[hocc23["TEN"] == 3, "WGTP"])

    # replicate-weight standard errors -------------------------------------
    A["q034"] = sdr_se(A["q007"], [wsum(old[c]) for c in PREPL])
    A["q035"] = sdr_se(A["q008"], [wsum(renter[c]) for c in HREPL])
    A["q036"] = sdr_se(A["q010"],
                       [wmean_frac(emp["WAGP"], emp[c]) * adj for c in PREPL])
    A["q037"] = sdr_se(med_h24 * adj,
                       [wmedian_q(hocc["HINCP"], hocc[c]) * adj for c in HREPL])
    A["q038"] = sdr_se(A["q017"],
                       [Fraction(100 * wsum(a25.loc[ba, c]), wsum(a25[c])) for c in PREPL])

    # format & write ----------------------------------------------------------
    q = pd.read_csv(QUESTIONS)
    rows, detail = [], []
    for qid, kind in zip(q["question_id"], q["answer_format"]):
        val = A[qid]
        ans = fmt(val, kind)
        rows.append((qid, ans))
        exact = to_dec(val)
        detail.append((qid, kind, f"{exact:.10f}" if not isinstance(val, int) else str(val), ans))
    pd.DataFrame(rows, columns=["question_id", "answer"]).to_csv(ROOT / "submission.csv", index=False)
    pd.DataFrame(detail, columns=["question_id", "format", "exact_value", "answer"]).to_csv(
        ROOT / "answers_detail.csv", index=False)
    for d in detail:
        print(*d, sep="\t")


if __name__ == "__main__":
    main()
