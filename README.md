# PUMS-BENCH: Deterministic Analytics over ACS PUMS (Texas)

Code that produces the submission for the Kaggle competition
[PUMS-BENCH](https://www.kaggle.com/competitions/pums-bench-deterministic-analytics-over-acs-pums):
38 exact-answer questions over the 2024 (and 2023) ACS 1-year PUMS for Texas.

**Result:** public score 1.00000, private score 1.00000 (38/38).

## Reproduce

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # (on macOS/Linux: .venv/bin/python)
python download_data.py   # downloads Census PUMS 2024 + 2023 Texas files, verifies SHA-256
python solve.py           # writes submission.csv and answers_detail.csv
```

Runs in ~15 seconds on a laptop.

## Files

| File | Purpose |
|---|---|
| `download_data.py` | Fetches `csv_ptx.zip` / `csv_htx.zip` for 2024 and 2023 from www2.census.gov, plus the data dictionaries and accuracy PDF; checks the 2024 checksums published on the competition page. |
| `solve.py` | Computes all 38 answers and formats them. |
| `comp/questions.csv` | The competition questions (CC0). |
| `submission.csv` | The submitted answers. |
| `answers_detail.csv` | Unrounded value behind every answer, for auditing rounding. |

## Method notes

- **Exact arithmetic.** Sums of weights are integers; means and ratios are kept as
  `fractions.Fraction`; standard errors use `decimal.Decimal` (60 digits). Rounding is
  half away from zero on the exact value, so no float artifacts at rounding boundaries.
- **Weighted quantiles** follow the questions' definition exactly: the smallest value *v*
  with cumulative weight (over distinct sorted values) ≥ the target share of total weight,
  compared in integers. The same routine is used with replicate weights, which may be negative.
- **Universes.** Occupied units = `TYPEHUGQ == 1 & NP >= 1`. Blank fields (e.g. `ESR` for
  persons under 16, `GRNTP`/`VALP` outside their universe) are read as missing and never
  counted as zero.
- **Joins.** Person ↔ household on `SERIALNO` read as a string (validated many-to-one, every
  person matched). The householder is the person with `SPORDER == 1`.
- **Dollar adjustments.** `ADJINC` (income) and `ADJHSG` (gross rent, property value) are
  checked to be constant within each file; each year uses its own factor
  (2024: ADJINC = 1.015250, ADJHSG = 1.000000; 2023: ADJINC = 1.019518). Medians are
  computed on the unadjusted values and then multiplied by the factor, as the questions specify.
- **Standard errors** use the successive difference replication formula
  SE = sqrt(4/80 · Σ (X_r − X)²) with the 80 replicate weights, recomputing ratios/medians
  in full for each replicate.
