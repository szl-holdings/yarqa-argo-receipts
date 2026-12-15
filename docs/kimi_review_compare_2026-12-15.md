# Kimi Pro review of the cross-source comparison and revision watch

Reviewer: kimi-k3.1-pro:cloud via Ollama on BETTERWITHAGE, Dec 15, 2026, about 8:52 AM ET. Input: live/compare.py,
live/revisions.py and the public (CHS-withheld) comparison numbers only; no CHS values were sent.
Raw output: C:\Users\steph\Documents\Dalhousie-YARQA-holo\review\kimi_compare_review.md (terminal control codes removed here).

## What was changed in response (same morning)
- Fit intercept: time is now centred; key renamed fitted_level_mid_window. UI labels now say "fitted M2-freq / K1-freq amp",
  with a fit_note that these are single-frequency fits, not separated constituents, and QC flags are recorded, not applied.
- Argo DATA_MODE short row: _row_diff pads short rows (the crash Kimi predicted had already happened once and was fixed).
- CO-OPS watch target now raises on an error or a missing data field instead of recording an empty dataset.
- Values hash is now order-independent (rows sorted); verdicts report keys changed, added and removed separately.
- Public runs force include_restricted=False inside compare.run() and revisions.run() when YARQA_PUBLIC or SPACE_ID is set.
- Storm-window wording: residuals are explicitly "not storm-surge attribution".
## Not changed (accepted limits)
- Argo watch parses the first profile and rounds to 3 decimals (stated in the code); JMA bulk byte changes may be new
  months, not revisions; polling cannot see a change that appears and reverts between observations. Restricted
  targets keep counts and hashes (no values) in the public watch file.

---

## 1) Correctness bugs

- `fit["mean"]` is the regression intercept at the window's first timestamp (`x = 0`), **not** the fitted or observed window mean. Centre time before fitting, or rename it `intercept_at_window_start`.
- The Argo parser returns four columns but ordinary rows contain only three values; `DATA_MODE` is appended as another malformed row. On the second successful Argo watch, `_row_diff` can index `row[3]` and raise `IndexError`, aborting the run.
- `_coops_target.parse()` treats a JSON response without `data`—including a possible HTTP-200 error response—as a successful empty dataset. That can 
manufacture an apparent deletion/change instead of recording a fetch failure.
- `_row_diff` reports distinct keys as "rows"; additions and removals are excluded from `rows_changed`. Its counts therefore need not describe changed rows.
- Fits need only 48 samples, with no rank/conditioning or coverage-distribution check. QC flags are recorded but not applied, so `coverage_pct: 100` means timestamps with values, not 100% quality-controlled data.

## 2) Licence/data-leak risks

The supplied public JSON contains no P1 values. However, the code does not 
establish the promised boundary:

- Both runners default to `include_restricted=True`, fetch P1, retain full 
results, and return those full results alongside the scrubbed view. Safety 
depends on every caller publishing only the second return value; the public API code is not supplied. The CLI also prints restricted summaries, 
making logs potentially sensitive.
- `revisions.public_view()` withholds P1 examples but leaves `n_rows`, matched/added/removed/changed counts, and verdict counts. These are not raw levels, but they conflict with `compare.py`'s broader promise to withhold derived statistics.
- Restricted-source error strings and request metadata are retained without a demonstrated sanitisation policy. Whether exceptions can embed values depends on the unseen connector code.
- Cache/log access controls are not shown. "Local" is a path convention, not an enforced security boundary.

## 3) Overclaiming risks in labels and wording

- `semidiurnal_band_amp` and `diurnal_band_amp` are amplitudes of single fitted M2- and K1-frequency sinusoids, not measurements of entire bands or 
validated tidal constituents.
- J1 covers December 2025 while O3 covers December 2026, with different datums. The note helps, but these are not synchronous, like-for-like series; means and extrema must not be compared directly.
- `residual_obs_minus_pred` is not automatically storm surge, prediction error attributable to Fiona, or a model-validation metric. For the Fiona window, O3's maximum residual is **+0.478 m at 2022-09-22 18:00 UTC**, while the minimum is **−0.381 m at 2022-09-25 02:00 UTC**. Neither should be presented as "Fiona's peak surge."

## 4) Can revision-watch report nonexistent changes or miss real ones?

**Both.**

- The values hash is row-order-sensitive: reordering identical observations can produce `values_changed=True` while keyed comparison finds no changes.
- JMA's fixed URL can serve a rolling bulk file. New members are real file 
changes, but not revisions to previously watched observations. Byte changes can likewise reflect packaging or metadata.
- Argo parsing examines only the first profile and rounds values to three decimals, potentially missing changes elsewhere or below that precision.
- Shared-column-only comparison can ignore renamed/removed fields. Additions/deletions can yield the misleading verdict "values changed (0 rows)."
- Polling cannot detect a revision that appears and reverts between observations.

## 5) Top 5 concrete fixes, most important first

1. **Architecturally isolate restricted sources:** public jobs must default to and enforce `include_restricted=False`; use separate local workers/storage, default-deny public schemas, and canary-value leak tests.
2. **Fix Argo row construction and validate every response:** represent `DATA_MODE` separately, handle all intended profiles, and reject CO-OPS error/empty payloads before recording observations.
3. **Canonicalise comparisons:** hash sorted, keyed, explicitly typed records; count additions/removals correctly; report actual row and key counts; test reordering, schema changes, duplicates, and rounding.
4. **Make targets and verdicts precise:** compare fixed JMA members/original row sets, distinguish file changes from water-level revisions, and never say "identical" beyond the parser's stated precision and scope.
5. **Correct scientific labels:** centre or rename the intercept, use "single-frequency fitted amplitude," expose QC/rank limitations, and label 
Fiona residuals and asynchronous cross-station summaries explicitly.