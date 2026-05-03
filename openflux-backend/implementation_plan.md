# Implementation Plan - Pipeline Integrity & Strategy Optimization

This plan addresses the critical issues of "Cross-Run Contamination" (Caching) and "Poor Strategy Selection" (Low Win Rate).

## Goal

Ensure the pipeline produces unique, isolated results for every run and only selects strategies with a positive expectancy (>50% Win Rate).

## 1. Pipeline Isolation (Fixing the Caching/Collision Bug)

**Problem:** Parallel runs share the same Dagster Asset Keys. The default IO Manager (Pickle) overwrites the single asset file. Downstream steps read the "latest" file, causing cross-run data leakage.
**Solution:** Bypass Dagster IO Manager for critical DataFrames. Use the `run_id` context to load artifacts explicitly from the `data/processed` directory, which is already isolated by run_id.

### Changes

#### `openflux_pipeline/assets/phase_6_backtest.py`

- Modify `backtest_results` to:
  - Keep `training_labels` and `entry_rules` as dependencies (for DAG ordering).
  - **IGNORE** the passed values.
  - **LOAD** `training_labels` from `data/processed/training_labels/run_id={current_run_id}`.
  - **LOAD** `entry_rules` from `data/processed/entry_rules/run_id={current_run_id}`.

_(Note: `phase_3_oracle` and `phase_5_miner` already save to these paths.)_

## 2. Strategy Optimization (Fixing the 27% Win Rate)

**Problem:** The Miner accepts rules with `test_precision > 0.35` (35%). This leads to losing strategies (27% WR) being selected.
**Solution:** Enforce stricter statistical standards.

### Changes

#### `openflux_pipeline/assets/phase_5_miner.py`

- Update `extract_tree_rules`:
  - Change `if prediction == 1 and test_precision > 0.35:`
  - To `if prediction == 1 and test_precision > 0.51:` (Requiring >51% Win Rate).
- Update `MiningConfig`:
  - Add `min_win_rate` parameter (default 0.51).

## 3. Verification

- Run a new Batch Analysis (1h, 4h, 1d) with the fix.
- Verify 4h, 1d results are **Not Identical** to 1h.
- Verify Win Rates are >50% (or no rules found if signal is weak).
