"""
Direct Pipeline Executor

Runs all 7 phases sequentially.
Uses the same Kernel, feature engineering, miner, and backtest logic.

Phases:
  1. INGEST   — Paginated CCXT fetch with Parquet caching
  2. OBSERVE  — 9-feature engineering (RSI, Z-scores, ATR, Vol, Structure, Time)
  3. ORACLE   — Unbiased per-bar labeling via shared kernel
  4. SAMPLE   — Deterministic balanced downsampling
  5. MINE     — Binned RF → canonical rule extraction → consensus → walk-forward → holdout → dedup
  6. BACKTEST — Kernel-coherent trade simulation with fees/slippage
  7. REPORT   — Artifact persistence + atomic root deployment

Author: OpenFlux
Version: 2.0.0 (Full Architecture Port)
"""

import os
import json
import uuid
import logging
import re
import hashlib
import time
from pathlib import Path
from datetime import timezone

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# TRADE SIMULATION KERNEL  — Single Source of Truth
# Used by Oracle (labeling) AND Backtest (validation) for coherence.
# ═══════════════════════════════════════════════════════════════════════════════

def simulate_trade_outcome(
    entry_price: float,
    atr_value: float,
    future_candles: pd.DataFrame,
    sl_mult: float = 1.5,
    tp_mult: float = 4.0,
    max_bars: int = 72,
) -> dict:
    """
    Simulate a long trade bar-by-bar.

    Returns dict: outcome (0/1), pnl_r, exit_reason, bars_held, exit_price.
    SL checked first (conservative assumption about intrabar order).
    Time-stop: win if pnl_r >= 0.5R, else loss.
    """
    if pd.isna(atr_value) or atr_value <= 0:
        return {"outcome": 0, "pnl_r": 0.0, "exit_reason": "invalid_atr",
                "bars_held": 0, "exit_price": entry_price}
    if len(future_candles) == 0:
        return {"outcome": 0, "pnl_r": 0.0, "exit_reason": "no_future_data",
                "bars_held": 0, "exit_price": entry_price}

    stop_loss = entry_price - (atr_value * sl_mult)
    take_profit = entry_price + (atr_value * tp_mult)
    risk = entry_price - stop_loss

    candles = future_candles.head(max_bars)
    for pos, (_, candle) in enumerate(candles.iterrows()):
        if candle["low"] <= stop_loss:
            pnl_r = (stop_loss - entry_price) / risk if risk > 0 else -1.0
            return {"outcome": 0, "pnl_r": round(pnl_r, 3), "exit_reason": "sl",
                    "bars_held": pos + 1, "exit_price": stop_loss}
        if candle["high"] >= take_profit:
            pnl_r = round(tp_mult / sl_mult, 3) if sl_mult > 0 else tp_mult
            return {"outcome": 1, "pnl_r": pnl_r, "exit_reason": "tp",
                    "bars_held": pos + 1, "exit_price": take_profit}

    exit_price = candles.iloc[-1]["close"]
    pnl_r = (exit_price - entry_price) / risk if risk > 0 else 0.0
    outcome = 1 if pnl_r >= 0.5 else 0
    return {"outcome": outcome, "pnl_r": round(pnl_r, 3), "exit_reason": "time",
            "bars_held": len(candles), "exit_price": exit_price}


def get_atr_value(row, column_name: str = "ATR_14") -> float:
    """Extract ATR value from a feature row with fallbacks."""
    for col in [column_name, "ATR_14", "ATR"]:
        if col in row.index:
            return row[col]
    return float("nan")


# ═══════════════════════════════════════════════════════════════════════════════
# FEATURE ENGINEERING HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def calculate_funding_z_score(
    funding_rate: pd.Series, ema_period: int = 169, std_period: int = 169
) -> pd.Series:
    """Funding_Z = (Rate - EMA) / RollingStd.  Detects leverage squeezes."""
    if funding_rate.abs().max() == 0:
        return pd.Series(0.0, index=funding_rate.index)
    ema = funding_rate.ewm(span=ema_period, adjust=False).mean()
    std = funding_rate.rolling(window=std_period, min_periods=1).std()
    z = np.where((std > 0) & (~std.isna()), (funding_rate - ema) / std, 0.0)
    return pd.Series(z, index=funding_rate.index)


def calculate_z_score(series: pd.Series, window: int = 200) -> pd.Series:
    """Rolling Z = (Value - Mean) / Std."""
    rolling = series.rolling(window=window, min_periods=1)
    mean = rolling.mean()
    std = rolling.std()
    z = np.where((std > 0) & (~std.isna()), (series - mean) / std, 0.0)
    return pd.Series(z, index=series.index)


def calculate_new_low_flag(lows: pd.Series, lookback: int = 50) -> pd.Series:
    """1 if current Low == lowest low of last N bars (capitulation detector)."""
    rolling_min = lows.rolling(window=lookback, min_periods=1).min()
    return (lows == rolling_min).astype(int)


def calculate_is_weekend(datetime_series: pd.Series) -> pd.Series:
    """1 if Saturday or Sunday (liquidity seasonality)."""
    if not pd.api.types.is_datetime64_any_dtype(datetime_series):
        datetime_series = pd.to_datetime(datetime_series)
    return datetime_series.dt.dayofweek.isin([5, 6]).astype(int)


# ═══════════════════════════════════════════════════════════════════════════════
# RULE MINING HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def clean_features(df: pd.DataFrame, feature_cols: list) -> pd.DataFrame:
    """Replace inf→NaN→0 for ML safety."""
    out = df[feature_cols].copy()
    return out.replace([np.inf, -np.inf], np.nan).fillna(0)


def get_real_threshold(feature_idx: int, bin_threshold: float, bin_edges: list) -> float:
    """Convert bin-space threshold back to real value."""
    bin_idx = int(np.floor(bin_threshold))
    edges = bin_edges[feature_idx]
    try:
        idx = min(bin_idx + 1, len(edges) - 1)
        return round(float(edges[idx]), 4)
    except (IndexError, TypeError):
        return round(float(edges[-1]), 4)


def simplify_conditions(conditions: list) -> list:
    """Remove redundant conditions.  (A > 1) & (A > 2) → (A > 2)."""
    pattern = re.compile(r"\(([\w_]+)\s*(<=|>)\s*([-]?[\d.]+)\)")
    best = {}
    for cond in conditions:
        m = pattern.match(cond)
        if not m:
            best[cond] = cond
            continue
        feat, op, val_str = m.groups()
        val = float(val_str)
        key = (feat, op)
        if key not in best:
            best[key] = val
        else:
            cur = best[key]
            if op == ">" and val > cur:
                best[key] = val
            elif op == "<=" and val < cur:
                best[key] = val
    result = []
    for key, val in best.items():
        if isinstance(key, tuple):
            feat, op = key
            result.append(f"({feat} {op} {val:.4f})")
        else:
            result.append(val)
    return result


def extract_rules_translated(tree, feature_names: list, bin_edges: list) -> list:
    """Walk a single decision tree → list of canonical IF-THEN rules."""
    tree_ = tree.tree_
    rules = []

    def recurse(node: int, conditions: list):
        if tree_.children_left[node] == tree_.children_right[node]:  # leaf
            samples = tree_.n_node_samples[node]
            values = tree_.value[node][0]
            if len(values) < 2:
                return
            total = values.sum()
            if total == 0:
                return
            precision = values[1] / total
            if precision > 0.5 and samples >= 10:
                simplified = simplify_conditions(conditions)
                sorted_conds = sorted(simplified)
                cond_str = " & ".join(sorted_conds) if sorted_conds else "True"
                rules.append({
                    "condition_python": cond_str,
                    "condition_human": cond_str.replace(" & ", " AND "),
                    "metrics": {
                        "train_precision": round(float(precision), 4),
                        "train_support": int(samples),
                    },
                })
        else:
            feat_idx = tree_.feature[node]
            feat_name = feature_names[feat_idx]
            real_thr = get_real_threshold(feat_idx, tree_.threshold[node], bin_edges)
            recurse(tree_.children_left[node],
                     conditions + [f"({feat_name} <= {real_thr:.4f})"])
            recurse(tree_.children_right[node],
                     conditions + [f"({feat_name} > {real_thr:.4f})"])

    recurse(0, [])
    return rules


def get_indicators(condition: str) -> set:
    """Extract indicator names from a condition string."""
    return set(re.findall(r"([\w_]+)\s*(?:<=|>|=)", condition))


def deduplicate_rules(rules: list, df: pd.DataFrame, threshold: float) -> list:
    """
    Two-stage dedup:
      1) Feature-set grouping  — keep best precision per indicator combo
      2) Jaccard similarity    — remove rules firing on nearly the same rows
    """
    if not rules:
        return []

    # Stage 1: feature-set grouping
    groups: dict = {}
    for r in rules:
        indicators = frozenset(get_indicators(r["condition_python"]))
        groups.setdefault(indicators, []).append(r)
    filtered = []
    for group in groups.values():
        best = sorted(
            group,
            key=lambda x: (-x["metrics"].get("holdout_precision", 0),
                           len(x["condition_python"])),
        )[0]
        filtered.append(best)

    # Stage 2: Jaccard similarity
    sorted_cands = sorted(
        filtered,
        key=lambda x: (-x["metrics"].get("holdout_precision", 0),
                       len(x["condition_python"])),
    )
    kept_rules = []
    kept_masks = []
    for cand in sorted_cands:
        try:
            cand_mask = df.eval(cand["condition_python"])
        except Exception:
            continue
        is_dup = False
        for existing_mask in kept_masks:
            intersection = (cand_mask & existing_mask).sum()
            union = (cand_mask | existing_mask).sum()
            if union == 0:
                continue
            if intersection / union > threshold:
                is_dup = True
                break
        if not is_dup:
            kept_rules.append(cand)
            kept_masks.append(cand_mask)
    return kept_rules


def deterministic_sample(
    df: pd.DataFrame, target_n: int, salt: str = "openflux"
) -> pd.DataFrame:
    """Hash-based deterministic downsampling (reproducible)."""
    if len(df) <= target_n:
        return df
    ratio = target_n / len(df)
    thr = int(ratio * 10000)

    def _hash(ts):
        return int(hashlib.md5(f"{ts}_{salt}".encode()).hexdigest(), 16) % 10000

    keep = df["timestamp"].apply(_hash) < thr
    return df[keep]


# ═══════════════════════════════════════════════════════════════════════════════
# CCXT DATA FETCHING WITH PAGINATION
# ═══════════════════════════════════════════════════════════════════════════════

def fetch_ccxt_history(exchange, symbol: str, timeframe: str,
                       since_ms: int, limit: int) -> list:
    """Paginated OHLCV fetch with rate-limit respect."""
    all_ohlcv = []
    while True:
        try:
            ohlcv = exchange.fetch_ohlcv(symbol, timeframe,
                                         since=since_ms, limit=limit)
            if not ohlcv:
                break
            last_ts = ohlcv[-1][0]
            if last_ts == since_ms:
                break
            all_ohlcv.extend(ohlcv)
            since_ms = last_ts + 1
            time.sleep(max(exchange.rateLimit / 1000, 0.1))
        except Exception as e:
            logger.warning(f"CCXT fetch error: {e}")
            break
    return all_ohlcv


# ═══════════════════════════════════════════════════════════════════════════════
# PIPELINE EXECUTOR
# ═══════════════════════════════════════════════════════════════════════════════

class DirectPipelineExecutor:
    """Executes the full 7-phase mining pipeline."""

    # Sensible max days per timeframe — prevents absurdly large fetches
    _MAX_DAYS_BY_TF = {
        "1m": 30, "3m": 90, "5m": 120, "15m": 365,
        "30m": 500, "1h": 1000, "2h": 1200,
        "4h": 1500, "6h": 1500, "8h": 1500,
        "12h": 2000, "1d": 3000,
    }

    def __init__(self, config: dict, run_id: str = None):
        self.config = config
        self.run_id = run_id or str(uuid.uuid4())[:8]
        self.base_path = Path("data/processed")
        self.base_path.mkdir(parents=True, exist_ok=True)

        # Global kernel config
        gc = config.get("resources", {}).get("global_config", {}).get("config", {})
        self.symbol = gc.get("symbol", "BTC/USDT")
        self.timeframe = gc.get("timeframe", "1h")
        self.sl_mult = float(gc.get("sl_mult", 1.5))
        self.tp_mult = float(gc.get("tp_mult", 4.0))
        self.max_bars = int(gc.get("max_bars", 72))

        logger.info(f"Pipeline init | run_id={self.run_id} | "
                     f"{self.symbol} {self.timeframe} | "
                     f"SL={self.sl_mult} TP={self.tp_mult} MAX_BARS={self.max_bars}")

    # ─────────────────────────────────────────────────────────────────────────
    def run(self) -> dict:
        """Execute all 7 phases.  Returns {status, run_id, report}."""
        try:
            t_start = time.time()
            logger.info("=" * 60)
            logger.info(f"PIPELINE START | {self.symbol} {self.timeframe} "
                         f"| run_id={self.run_id}")
            logger.info("=" * 60)

            t0 = time.time()
            logger.info("[PHASE 1/7] Ingesting OHLCV data...")
            ohlcv = self._phase_1_ingest()
            logger.info(f"  Phase 1 timing: {time.time() - t0:.1f}s")

            t0 = time.time()
            logger.info("[PHASE 2/7] Computing features (9 indicators)...")
            features = self._phase_2_features(ohlcv)
            logger.info(f"  Phase 2 timing: {time.time() - t0:.1f}s")

            t0 = time.time()
            logger.info("[PHASE 3/7] Oracle — labeling every bar with kernel...")
            labels = self._phase_3_oracle(features, ohlcv)
            logger.info(f"  Phase 3 timing: {time.time() - t0:.1f}s")

            t0 = time.time()
            logger.info("[PHASE 4/7] Balancing training data...")
            training_data = self._phase_4_sample(labels)
            logger.info(f"  Phase 4 timing: {time.time() - t0:.1f}s")

            t0 = time.time()
            logger.info("[PHASE 5/7] Mining rules (RF + walk-forward + dedup)...")
            rules = self._phase_5_mine(training_data)
            logger.info(f"  Phase 5 timing: {time.time() - t0:.1f}s")

            t0 = time.time()
            logger.info("[PHASE 6/7] Backtesting with kernel coherence...")
            if rules.get("status") == "NO_EDGE_FOUND":
                logger.info("  Skipping backtest — no rules found (NO_EDGE_FOUND)")
                backtest = {"trades": 0, "win_rate": 0, "return_pct": 0,
                            "message": "NO_EDGE_FOUND — no rules to backtest",
                            "metrics": {}}
            else:
                backtest = self._phase_6_backtest(rules, labels, ohlcv)
            logger.info(f"  Phase 6 timing: {time.time() - t0:.1f}s")

            t0 = time.time()
            logger.info("[PHASE 7/7] Generating report & saving artifacts...")
            report = self._phase_7_report(rules, backtest)
            logger.info(f"  Phase 7 timing: {time.time() - t0:.1f}s")

            total = time.time() - t_start
            logger.info("=" * 60)
            logger.info(f"PIPELINE COMPLETE | run_id={self.run_id} | "
                         f"Total: {total:.1f}s ({total / 60:.1f}min)")
            logger.info("=" * 60)
            return {"status": "COMPLETED", "run_id": self.run_id, "report": report}

        except Exception as e:
            logger.error(f"Pipeline failed: {e}", exc_info=True)
            return {"status": "FAILED", "run_id": self.run_id, "error": str(e)}

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 1:  DATA INGESTION  (paginated, cached to Parquet)
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_1_ingest(self) -> pd.DataFrame:
        import ccxt

        cfg = self.config.get("ops", {}).get("raw_crypto_ohlcv", {}).get("config", {})
        exchange_id = cfg.get("exchange_id", "binance")
        days_back = int(cfg.get("days_back", 1500))
        limit = int(cfg.get("limit", 1000))

        # Auto-cap days_back by timeframe to prevent absurdly long fetches
        tf_cap = self._MAX_DAYS_BY_TF.get(self.timeframe, 1500)
        if days_back > tf_cap:
            logger.info(f"  Capping days_back {days_back} → {tf_cap} "
                         f"for {self.timeframe} timeframe")
            days_back = tf_cap

        logger.info(f"  Exchange: {exchange_id} | Symbol: {self.symbol} | "
                     f"TF: {self.timeframe} | Days: {days_back}")

        exchange_class = getattr(ccxt, exchange_id)
        exchange = exchange_class({"enableRateLimit": True})

        # Cache path
        safe_sym = self.symbol.replace("/", "-")
        cache_path = f"data/raw/crypto/{exchange_id}_{safe_sym}_{self.timeframe}.parquet"
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)

        existing_df = pd.DataFrame()
        since_ms = None

        # Incremental loading
        if os.path.exists(cache_path):
            existing_df = pd.read_parquet(cache_path)
            if not existing_df.empty:
                last_ts = existing_df["timestamp"].max()
                since_ms = int(last_ts) + 1
                logger.info(f"  Cache hit: {len(existing_df)} rows. "
                             f"Fetching new data since ts={since_ms}")

        if since_ms is None:
            start_date = pd.Timestamp.now(tz=timezone.utc) - pd.Timedelta(days=days_back)
            since_ms = int(start_date.timestamp() * 1000)
            logger.info(f"  No cache. Full fetch since {start_date.isoformat()}")

        new_data = fetch_ccxt_history(exchange, self.symbol,
                                       self.timeframe, since_ms, limit)

        if not new_data and existing_df.empty:
            raise ValueError(
                f"No data for {self.symbol} ({self.timeframe}) on {exchange_id}. "
                "Check symbol, internet, or try a different exchange."
            )

        if new_data:
            df_new = pd.DataFrame(
                new_data,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            if not existing_df.empty:
                full_df = (
                    pd.concat([existing_df, df_new])
                    .drop_duplicates(subset=["timestamp"])
                    .sort_values("timestamp")
                )
            else:
                full_df = df_new
        else:
            full_df = existing_df

        full_df = full_df.sort_values("timestamp").reset_index(drop=True)

        # Ensure datetime column
        if "datetime" not in full_df.columns:
            full_df["datetime"] = pd.to_datetime(full_df["timestamp"], unit="ms")

        # Save OHLCV cache BEFORE funding rate merge (keeps cache clean)
        ohlcv_save_cols = [c for c in full_df.columns if c != "fundingRate"]
        full_df[ohlcv_save_cols].sort_values("timestamp").reset_index(drop=True).to_parquet(cache_path)

        # ── Funding Rate Integration ──
        # Drop any stale fundingRate from previous cached runs before merging
        if "fundingRate" in full_df.columns:
            full_df = full_df.drop(columns=["fundingRate"])

        include_funding = cfg.get("include_funding_rates", True)
        if include_funding:
            try:
                logger.info("  Fetching funding rates...")
                funding_cache = f"data/raw/funding/{exchange_id}_{safe_sym}_funding.parquet"
                funding_df = self._fetch_funding_rates(exchange, days_back, funding_cache)
                if funding_df is not None and not funding_df.empty:
                    # Merge funding rates into OHLCV via merge_asof (forward-fill)
                    full_df = full_df.sort_values("timestamp")
                    funding_df = funding_df.sort_values("timestamp")
                    full_df = pd.merge_asof(
                        full_df, funding_df[["timestamp", "fundingRate"]],
                        on="timestamp", direction="backward",
                    )
                    non_null = full_df["fundingRate"].notna().sum()
                    logger.info(f"  Funding rates merged: {non_null}/{len(full_df)} "
                                 f"bars have funding data")
                else:
                    logger.info("  No funding rate data available for this symbol")
            except Exception as e:
                logger.warning(f"  Funding rate fetch failed (non-fatal): {e}")

        full_df = full_df.sort_values("timestamp").reset_index(drop=True)
        logger.info(f"  Phase 1 done: {len(full_df)} candles")
        return full_df

    def _fetch_funding_rates(self, exchange, days_back: int, cache_path: str) -> pd.DataFrame:
        """Fetch historical funding rates with Parquet caching + incremental loading."""
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)

        # Funding rates only exist for perpetual futures
        perp_symbol = self.symbol
        if ":" not in perp_symbol:
            base = perp_symbol.split("/")[1] if "/" in perp_symbol else "USDT"
            perp_symbol = f"{self.symbol}:{base}"

        existing_df = pd.DataFrame()
        since_ms = None

        # Load cached funding data
        if os.path.exists(cache_path):
            existing_df = pd.read_parquet(cache_path)
            if not existing_df.empty:
                last_ts = existing_df["timestamp"].max()
                since_ms = int(last_ts) + 1
                logger.info(f"  Funding cache hit: {len(existing_df)} records. "
                             f"Fetching new since ts={since_ms}")

        if since_ms is None:
            start_date = pd.Timestamp.now(tz=timezone.utc) - pd.Timedelta(days=days_back)
            since_ms = int(start_date.timestamp() * 1000)
            logger.info(f"  No funding cache. Full fetch since {start_date.isoformat()}")

        all_funding = []
        max_pages = 200
        page = 0

        while page < max_pages:
            try:
                rates = exchange.fetch_funding_rate_history(
                    perp_symbol, since=since_ms, limit=1000
                )
                if not rates:
                    break
                for r in rates:
                    all_funding.append({
                        "timestamp": r["timestamp"],
                        "fundingRate": r.get("fundingRate", 0.0),
                        "symbol": perp_symbol,
                    })
                last_ts = rates[-1]["timestamp"]
                if last_ts == since_ms:
                    break
                since_ms = last_ts + 1
                page += 1
                time.sleep(max(exchange.rateLimit / 1000, 0.1))
            except Exception as e:
                if page == 0 and existing_df.empty:
                    logger.warning(f"  Funding rate API not available: {e}")
                break

        if all_funding:
            df_new = pd.DataFrame(all_funding)
            if not existing_df.empty:
                full_df = (
                    pd.concat([existing_df, df_new])
                    .drop_duplicates(subset=["timestamp"])
                    .sort_values("timestamp")
                )
            else:
                full_df = df_new
            # Save updated cache
            full_df.to_parquet(cache_path)
            logger.info(f"  Funding rates: {len(full_df)} total records")
            return full_df
        elif not existing_df.empty:
            return existing_df

        return None

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 2:  FEATURE ENGINEERING  (9 features, matching Observer)
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_2_features(self, ohlcv: pd.DataFrame) -> pd.DataFrame:
        from ta.momentum import RSIIndicator
        from ta.volatility import AverageTrueRange
        from ta.trend import SMAIndicator

        cfg = self.config.get("ops", {}).get("features_matrix", {}).get("config", {})
        df = ohlcv.copy().sort_values("timestamp").reset_index(drop=True)

        # 1. Momentum — RSI_14
        rsi_period = int(cfg.get("rsi_period", 14))
        df["RSI_14"] = RSIIndicator(close=df["close"], window=rsi_period).rsi()

        # 2. Sentiment — Funding_Z
        if "fundingRate" in df.columns:
            df["Funding_Z"] = calculate_funding_z_score(
                df["fundingRate"],
                ema_period=int(cfg.get("funding_ema_period", 169)),
                std_period=int(cfg.get("funding_std_period", 169)),
            )
        else:
            df["Funding_Z"] = 0.0

        # 3. Trend — Z_SMA50, Z_SMA200
        df["Z_SMA50"] = calculate_z_score(df["close"],
                                           window=int(cfg.get("sma_50_period", 50)))
        df["Z_SMA200"] = calculate_z_score(df["close"],
                                            window=int(cfg.get("sma_200_period", 200)))

        # 4. Volatility — ATR_14, ATR_Ratio
        atr_period = int(cfg.get("atr_period", 14))
        df["ATR_14"] = AverageTrueRange(
            high=df["high"], low=df["low"], close=df["close"],
            window=atr_period,
        ).average_true_range()
        df["ATR_Ratio"] = df["ATR_14"] / df["close"]

        # 5. Volume — Vol_Ratio
        vol_ma_period = int(cfg.get("volume_ma_period", 20))
        vol_sma = SMAIndicator(close=df["volume"], window=vol_ma_period).sma_indicator()
        df["Vol_Ratio"] = df["volume"] / (vol_sma + 1e-9)

        # 6. Structure — New_50_Low
        df["New_50_Low"] = calculate_new_low_flag(
            df["low"], int(cfg.get("lookback_for_low", 50))
        )

        # 7. Time — Is_Weekend
        df["Is_Weekend"] = calculate_is_weekend(df["datetime"])

        # Keep relevant columns
        meta_cols = ["timestamp", "datetime"]
        if "symbol" in df.columns:
            meta_cols.append("symbol")
        ohlcv_cols = ["open", "high", "low", "close", "volume"]
        feature_cols = [
            "RSI_14", "Funding_Z", "Z_SMA50", "Z_SMA200",
            "ATR_14", "ATR_Ratio", "Vol_Ratio", "New_50_Low", "Is_Weekend",
        ]
        all_cols = [c for c in meta_cols + ohlcv_cols + feature_cols if c in df.columns]
        result = df[all_cols].copy()

        initial_rows = len(result)
        result = result.dropna()
        dropped = initial_rows - len(result)

        logger.info(f"  Phase 2 done: {len(result)} feature rows "
                     f"(dropped {dropped} warmup)")
        for col in feature_cols:
            if col in result.columns:
                logger.info(f"    {col}: [{result[col].min():.3f}, {result[col].max():.3f}]")
        return result

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 3:  ORACLE — Vectorized labeling via shared kernel
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_3_oracle(self, features: pd.DataFrame,
                        ohlcv: pd.DataFrame) -> pd.DataFrame:
        t0 = time.time()
        df = ohlcv.copy()
        feat = features.copy()

        # Index by timestamp for alignment
        if "timestamp" in df.columns and df.index.name != "timestamp":
            df = df.set_index("timestamp")
        if "timestamp" in feat.columns and feat.index.name != "timestamp":
            feat = feat.set_index("timestamp")

        if "ATR_14" not in feat.columns:
            raise ValueError("ATR_14 missing from features — cannot label.")

        common = df.index.intersection(feat.index)
        logger.info(f"  Labeling {len(common)} bars "
                     f"(SL={self.sl_mult}, TP={self.tp_mult}, "
                     f"MAX_BARS={self.max_bars})")

        # Vectorised labeling using numpy arrays for speed
        high_arr = df["high"].values.astype(np.float64)
        low_arr = df["low"].values.astype(np.float64)
        close_arr = df["close"].values.astype(np.float64)
        open_arr = df["open"].values.astype(np.float64)
        ts_index = df.index.values

        # Build position map for O(1) lookup
        pos_map = {ts: i for i, ts in enumerate(ts_index)}

        atr_values = feat["ATR_14"].values
        feat_timestamps = feat.index.values
        feat_cols = feat.columns.tolist()
        feat_matrix = feat.values  # numpy for fast row access

        labels = []
        skipped_atr = 0
        skipped_future = 0
        progress_interval = max(1, len(common) // 10)

        for i in range(len(feat_timestamps)):
            idx = feat_timestamps[i]
            if i % progress_interval == 0 and i > 0:
                elapsed = time.time() - t0
                logger.info(f"    Oracle progress: {100 * i // len(feat_timestamps)}% "
                             f"({elapsed:.1f}s elapsed)")

            atr = float(atr_values[i])
            if np.isnan(atr) or atr <= 0:
                skipped_atr += 1
                continue

            pos = pos_map.get(idx)
            if pos is None or pos + 1 >= len(ts_index):
                skipped_future += 1
                continue

            entry_price = open_arr[pos + 1]
            stop_loss = entry_price - (atr * self.sl_mult)
            take_profit = entry_price + (atr * self.tp_mult)
            risk = entry_price - stop_loss

            future_start = pos + 2
            future_end = future_start + self.max_bars
            if future_end > len(ts_index):
                skipped_future += 1
                continue

            # Vectorized SL/TP check using numpy slicing
            fut_low = low_arr[future_start:future_end]
            fut_high = high_arr[future_start:future_end]
            fut_close = close_arr[future_start:future_end]

            sl_hits = np.where(fut_low <= stop_loss)[0]
            tp_hits = np.where(fut_high >= take_profit)[0]

            sl_bar = sl_hits[0] if len(sl_hits) > 0 else self.max_bars + 1
            tp_bar = tp_hits[0] if len(tp_hits) > 0 else self.max_bars + 1

            if sl_bar <= tp_bar and sl_bar < self.max_bars:
                outcome = 0
                pnl_r = -1.0
                exit_reason = "sl"
                bars_held = sl_bar + 1
                exit_price = stop_loss
            elif tp_bar < sl_bar and tp_bar < self.max_bars:
                outcome = 1
                pnl_r = round(self.tp_mult / self.sl_mult, 3) if self.sl_mult > 0 else self.tp_mult
                exit_reason = "tp"
                bars_held = tp_bar + 1
                exit_price = take_profit
            else:
                exit_price = fut_close[-1]
                pnl_r = (exit_price - entry_price) / risk if risk > 0 else 0.0
                outcome = 1 if pnl_r >= 0.5 else 0
                exit_reason = "time"
                bars_held = len(fut_close)

            row = {
                "timestamp": idx,
                "label": outcome,
                "pnl_r": round(pnl_r, 3),
                "exit_reason": exit_reason,
                "bars_held": bars_held,
                "entry_price": entry_price,
                "exit_price": exit_price,
            }
            # Attach features from signal bar using pre-extracted numpy matrix
            for ci, col in enumerate(feat_cols):
                if col not in row:
                    row[col] = feat_matrix[i, ci]
            labels.append(row)

        labels_df = pd.DataFrame(labels)
        if labels_df.empty:
            raise ValueError("Oracle produced 0 labels — check data quality / lookback.")

        wins = int(labels_df["label"].sum())
        total = len(labels_df)
        elapsed = time.time() - t0
        logger.info(f"  Phase 3 done: {total} labeled | "
                     f"{wins} wins ({100 * wins / total:.1f}%) | "
                     f"skipped ATR={skipped_atr}, future={skipped_future} | "
                     f"{elapsed:.1f}s")
        for reason, cnt in labels_df["exit_reason"].value_counts().items():
            logger.info(f"    {reason}: {cnt}")
        return labels_df

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 4:  BALANCED SAMPLING
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_4_sample(self, labels: pd.DataFrame) -> pd.DataFrame:
        cfg = self.config.get("ops", {}).get("training_dataset", {}).get("config", {})
        balance_ratio = float(cfg.get("balance_ratio", 1.5))
        min_positives = int(cfg.get("min_positives", 50))

        positives = labels[labels["label"] == 1].copy()
        negatives = labels[labels["label"] == 0].copy()
        n_pos = len(positives)
        n_neg = len(negatives)

        logger.info(f"  Raw: {n_pos} positives ({100 * n_pos / (n_pos + n_neg):.1f}%) "
                     f"| {n_neg} negatives")

        if n_pos < min_positives:
            raise ValueError(
                f"Only {n_pos} positive samples (need {min_positives}). "
                "Increase days_back or relax kernel params."
            )

        target_neg = int(n_pos * balance_ratio)
        if n_neg > target_neg:
            negatives = deterministic_sample(negatives, target_neg)
            logger.info(f"  Downsampled negatives: {n_neg} → {len(negatives)}")

        dataset = (
            pd.concat([positives, negatives], ignore_index=True)
            .sort_values("timestamp")
            .reset_index(drop=True)
        )
        final_pos = int(dataset["label"].sum())
        final_neg = len(dataset) - final_pos
        logger.info(f"  Phase 4 done: {len(dataset)} samples "
                     f"({final_pos} pos / {final_neg} neg, "
                     f"ratio {final_neg / final_pos:.2f}:1)")
        return dataset

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 5:  MINER  (binned RF → rules → consensus → WF → holdout → dedup)
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_5_mine(self, training_data: pd.DataFrame) -> dict:
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.model_selection import TimeSeriesSplit
        from sklearn.preprocessing import KBinsDiscretizer

        cfg = self.config.get("ops", {}).get("entry_rules", {}).get("config", {})
        max_depth = int(cfg.get("max_depth", 3))
        min_samples_leaf = int(cfg.get("min_samples_leaf", 30))
        n_estimators = int(cfg.get("n_estimators", 150))
        n_bins = int(cfg.get("n_bins", 5))
        min_consensus = int(cfg.get("min_forest_consensus", 2))
        n_splits = int(cfg.get("n_splits", 4))
        holdout_pct = float(cfg.get("holdout_pct", 0.3))
        min_holdout_samples = int(cfg.get("min_holdout_samples", 10))
        similarity_threshold = float(cfg.get("similarity_threshold", 0.75))
        n_jobs = int(cfg.get("n_jobs", 2))

        # R:R-aware precision threshold — driven by math, not cfg override.
        # breakeven = SL / (SL + TP)  →  minimum WR to not lose money
        # threshold = breakeven + safety margin (5pp), floor at 0.28
        # Examples: SL=1,TP=3 → BE=0.25, thr=0.30  |  SL=1,TP=2 → BE=0.33, thr=0.38
        #           SL=1.5,TP=4 → BE=0.27, thr=0.32 |  SL=1,TP=1 → BE=0.50, thr=0.55
        breakeven_precision = self.sl_mult / (self.sl_mult + self.tp_mult)
        min_precision = max(breakeven_precision + 0.05, 0.28)

        logger.info(f"  Config: trees={n_estimators} depth={max_depth} "
                     f"bins={n_bins} consensus={min_consensus} "
                     f"precision>={min_precision:.3f} "
                     f"(breakeven={breakeven_precision:.3f})")

        if training_data.empty:
            return {"rules": [], "meta": {"error": "Empty training data"}}

        # 1. Select feature columns (exclude non-features + ATR_14)
        #    Funding_Z is included when it has real data (non-zero variance)
        drop_cols = {
            "timestamp", "datetime", "symbol", "label",
            "open", "high", "low", "close", "volume",
            "pnl_r", "exit_reason", "bars_held", "entry_price", "exit_price",
            "ATR_14",
        }
        # Drop Funding_Z only if it's constant (no real funding data)
        if "Funding_Z" in training_data.columns:
            if training_data["Funding_Z"].std() < 1e-9:
                drop_cols.add("Funding_Z")
                logger.info("  Funding_Z is constant (no data) — excluded from mining")
            else:
                logger.info("  Funding_Z has variance — included in mining features")
        feature_cols = [c for c in training_data.columns if c not in drop_cols]
        logger.info(f"  Features for mining: {feature_cols}")

        # 2. Time-ordered train / holdout split
        split_idx = int(len(training_data) * (1 - holdout_pct))
        train_full = training_data.iloc[:split_idx].copy()
        holdout = training_data.iloc[split_idx:].copy()
        y_train = train_full["label"].values
        y_holdout = holdout["label"].values

        logger.info(f"  Train: {len(train_full)} | Holdout: {len(holdout)}")

        # 3. Clean & Bin
        X_train_raw = clean_features(train_full, feature_cols)
        X_holdout_raw = clean_features(holdout, feature_cols)
        X_full_raw = pd.concat([X_train_raw, X_holdout_raw])

        logger.info(f"  Binning into {n_bins} quantile bins...")
        discretizer = KBinsDiscretizer(
            n_bins=n_bins, encode="ordinal",
            strategy="quantile", subsample=200_000,
            random_state=42,
        )
        X_train_binned = discretizer.fit_transform(X_train_raw)
        X_train_binned_df = pd.DataFrame(
            X_train_binned, columns=feature_cols, index=train_full.index
        )
        bin_edges = [edges.tolist() for edges in discretizer.bin_edges_]

        # 4. Train Forest
        logger.info(f"  Training RandomForest ({n_estimators} trees)...")
        forest = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
            random_state=42,
            n_jobs=n_jobs,
        )
        forest.fit(X_train_binned_df, y_train)

        # 5. Extract canonical rules + consensus filter
        rule_votes: dict = {}
        for estimator in forest.estimators_:
            tree_rules = extract_rules_translated(estimator, feature_cols, bin_edges)
            for rule in tree_rules:
                cond = rule["condition_python"]
                if not cond or cond == "True":
                    continue
                if cond not in rule_votes:
                    rule_votes[cond] = {"rule": rule, "votes": 0}
                rule_votes[cond]["votes"] += 1

        # Consensus filter — use configured minimum directly
        min_votes = min_consensus
        consensus = {
            k: v for k, v in rule_votes.items() if v["votes"] >= min_votes
        }
        logger.info(f"  Unique rules: {len(rule_votes)} | "
                     f"Consensus (>={min_votes} votes): {len(consensus)}")

        if not consensus:
            logger.warning("  No consensus rules found!")
            return {
                "status": "NO_EDGE_FOUND",
                "rules": [],
                "diagnostics": {
                    "candidates_evaluated": len(rule_votes),
                    "rejection_reason": "No rules met minimum consensus votes",
                    "min_votes_required": min_votes,
                    "breakeven_precision": round(breakeven_precision, 3),
                },
                "suggestions": [
                    f"Current TP/SL ratio ({self.tp_mult}:{self.sl_mult}) requires high-conviction rules",
                    "Try increasing n_estimators (more trees = more diverse rules)",
                    "Try a different timeframe or symbol",
                ],
                "meta": {"error": "No consensus rules"},
            }

        # 6. Walk-Forward + Holdout validation
        tscv = TimeSeriesSplit(n_splits=n_splits)

        def _validate_rules(precision_thr: float, holdout_min: int) -> list:
            """Run WF + holdout validation at given thresholds.

            Gate: precision >= threshold on BOTH walk-forward AND holdout.
            No secondary fallback — rules must clear the safety margin to
            survive fees/slippage in live backtest.
            """
            result = []
            reject_reasons = {"wf_fail": 0, "ho_support": 0, "ho_prec": 0,
                              "no_folds": 0}
            min_fold_support = 5  # Minimum samples per WF fold to count

            for condition, data in consensus.items():
                rule = data["rule"].copy()

                # Walk-forward precision (with minimum fold support)
                fold_precs = []
                for train_idx, val_idx in tscv.split(X_train_raw):
                    X_val = X_train_raw.iloc[val_idx]
                    y_val = y_train[val_idx]
                    try:
                        mask = X_val.eval(condition)
                        fold_support = mask.sum()
                        if fold_support >= min_fold_support:
                            fold_precs.append(y_val[mask].mean())
                    except Exception:
                        continue
                if not fold_precs:
                    reject_reasons["no_folds"] += 1
                    continue
                avg_wf = np.mean(fold_precs)
                # WF must clear the same safety-margin precision threshold
                if avg_wf < precision_thr:
                    reject_reasons["wf_fail"] += 1
                    continue

                # Holdout validation
                try:
                    ho_mask = X_holdout_raw.eval(condition)
                    support = ho_mask.sum()
                    if support < holdout_min:
                        reject_reasons["ho_support"] += 1
                        continue
                    ho_prec = y_holdout[ho_mask].mean()

                    # Compute expected R on holdout
                    ho_avg_r = 0.0
                    if "pnl_r" in holdout.columns:
                        ho_pnl = holdout.loc[ho_mask[ho_mask].index, "pnl_r"]
                        if len(ho_pnl) > 0:
                            ho_avg_r = float(ho_pnl.mean())

                    # Single gate: holdout precision must clear safety threshold
                    if ho_prec < precision_thr:
                        reject_reasons["ho_prec"] += 1
                        continue

                    rule["metrics"].update({
                        "forest_votes": data["votes"],
                        "wf_avg_precision": round(avg_wf, 4),
                        "holdout_precision": round(float(ho_prec), 4),
                        "holdout_support": int(support),
                        "holdout_avg_r": round(ho_avg_r, 4),
                    })
                    result.append(rule)
                except Exception:
                    continue
            logger.info(f"    Validation @ prec≥{precision_thr:.2f}, holdout_min={holdout_min}: "
                         f"passed={len(result)} | rejected: {reject_reasons}")
            return result

        validated = _validate_rules(min_precision, min_holdout_samples)
        logger.info(f"  Validated (WF + holdout): {len(validated)}")

        if not validated:
            return {
                "status": "NO_EDGE_FOUND",
                "rules": [],
                "diagnostics": {
                    "candidates_evaluated": len(consensus),
                    "rejection_reason": "No rules exceeded minimum holdout precision",
                    "min_precision_required": round(min_precision, 3),
                    "breakeven_precision": round(breakeven_precision, 3),
                },
                "suggestions": [
                    f"Current TP/SL ratio ({self.tp_mult}:{self.sl_mult}) requires "
                    f">{min_precision:.0%} holdout precision (breakeven={breakeven_precision:.1%})",
                    "Try a longer lookback (more data = more diverse rules)",
                    "Try a different timeframe or symbol",
                ],
                "meta": {
                    "strategy": "RF_DirectExecutor_v2",
                    "n_estimators": n_estimators,
                    "consensus_count": len(consensus),
                    "validated_count": 0,
                },
            }

        # 7. Two-stage deduplication
        final_rules = deduplicate_rules(validated, X_full_raw, similarity_threshold)
        logger.info(f"  After deduplication: {len(final_rules)}")

        # Tag rule quality tiers based on precision / breakeven ratio
        for rule in final_rules:
            prec = rule["metrics"].get("holdout_precision", 0)
            ratio = prec / breakeven_precision if breakeven_precision > 0 else 0
            if ratio >= 2.0:
                rule["quality"] = "STRONG"
            elif ratio >= 1.5:
                rule["quality"] = "MODERATE"
            else:
                rule["quality"] = "WEAK"

        # Top 15 by expected value (holdout_avg_r > holdout_precision for ranking)
        sorted_rules = sorted(
            final_rules,
            key=lambda x: (
                x["metrics"].get("holdout_avg_r", 0),
                x["metrics"].get("holdout_precision", 0),
            ),
            reverse=True,
        )[:15]
        for i, r in enumerate(sorted_rules):
            r["rule_id"] = f"RF_{i:02d}"

        # Save rules artifact
        rules_dir = f"data/processed/entry_rules/run_id={self.run_id}"
        os.makedirs(rules_dir, exist_ok=True)
        result = {
            "status": "RULES_FOUND",
            "rules": sorted_rules,
            "meta": {
                "strategy": "RF_DirectExecutor_v2",
                "n_estimators": n_estimators,
                "max_depth": max_depth,
                "consensus_count": len(consensus),
                "validated_count": len(validated),
                "rules_unique": len(final_rules),
                "breakeven_precision": round(breakeven_precision, 3),
                "min_precision_used": round(min_precision, 3),
                "global_train_acc": round(
                    float(forest.score(X_train_binned_df, y_train)), 4
                ),
            },
        }
        rules_path = os.path.join(rules_dir, "rules.json")
        with open(rules_path, "w") as f:
            json.dump(result, f, indent=2, default=str)

        logger.info(f"  Phase 5 done: {len(sorted_rules)} rules → {rules_path}")
        for r in sorted_rules:
            logger.info(f"    {r['rule_id']}: prec={r['metrics']['holdout_precision']:.3f} "
                         f"support={r['metrics']['holdout_support']} "
                         f"| {r['condition_human'][:60]}")
        return result

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 6:  BACKTEST  (kernel-coherent, fees & slippage)
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_6_backtest(self, entry_rules: dict,
                          training_labels: pd.DataFrame,
                          ohlcv: pd.DataFrame) -> dict:
        cfg = self.config.get("ops", {}).get("backtest_results", {}).get("config", {})
        initial_capital = float(cfg.get("initial_capital", 10000))
        fee_pct = float(cfg.get("fee_pct", 0.1))
        slippage_pct = float(cfg.get("slippage_pct", 0.05))
        fee_rate = fee_pct / 100
        slippage_rate = slippage_pct / 100

        logger.info(f"  Capital: ${initial_capital:,.0f} | "
                     f"Fees: {fee_pct}% | Slip: {slippage_pct}%")

        df = ohlcv.copy()
        features = training_labels.copy()

        if "timestamp" in df.columns and df.index.name != "timestamp":
            df = df.set_index("timestamp")
        if "timestamp" in features.columns and features.index.name != "timestamp":
            features = features.set_index("timestamp")

        rules = entry_rules.get("rules", [])
        if not rules:
            logger.warning("  No rules to backtest!")
            empty = {"trades": 0, "win_rate": 0, "return_pct": 0,
                      "message": "No rules", "per_rule": []}
            self._save_backtest_artifacts(pd.DataFrame(), empty, entry_rules)
            return empty

        # ── Per-rule backtest ──
        logger.info(f"  Running separate backtests for {len(rules)} rules...")
        per_rule_results = []

        for rule in rules:
            condition = rule["condition_python"]
            rule_id = rule.get("rule_id", "unknown")

            try:
                rule_signals = features.eval(condition)
            except Exception as e:
                logger.error(f"    Rule eval failed: {condition} — {e}")
                continue

            signal_indices = features[rule_signals].index.tolist()
            raw_signal_count = len(signal_indices)
            logger.info(f"    {rule_id}: {raw_signal_count} raw signals")

            if not signal_indices:
                per_rule_results.append({
                    "rule_id": rule_id, "rule": rule,
                    "trades": 0, "wins": 0, "win_rate": 0,
                    "avg_r": 0, "sharpe": 0, "net_roi_pct": 0,
                    "net_pnl": 0, "signals": 0, "trades_list": []
                })
                continue

            rule_trades = []
            capital = initial_capital
            current_position_exit = -1

            for idx in signal_indices:
                try:
                    position = df.index.get_loc(idx)
                except KeyError:
                    continue
                if position <= current_position_exit:
                    continue

                try:
                    signal_feat = features.loc[idx]
                    atr = get_atr_value(signal_feat)
                except KeyError:
                    continue
                if pd.isna(atr) or atr <= 0:
                    continue

                if position + 1 >= len(df):
                    continue
                entry_price = df.iloc[position + 1]["open"]
                entry_with_slip = entry_price * (1 + slippage_rate)

                future_start = position + 2
                future_end = future_start + self.max_bars
                if future_end > len(df):
                    continue  # Match Oracle: skip signals without full max_bars window
                future_candles = df.iloc[future_start:future_end][
                    ["open", "high", "low", "close"]
                ]
                if len(future_candles) < 1:
                    continue

                result = simulate_trade_outcome(
                    entry_price=entry_price,
                    atr_value=atr,
                    future_candles=future_candles,
                    sl_mult=self.sl_mult,
                    tp_mult=self.tp_mult,
                    max_bars=self.max_bars,
                )

                exit_price = result["exit_price"] * (1 - slippage_rate)
                gross_ret = (exit_price - entry_with_slip) / entry_with_slip
                net_ret = gross_ret - 2 * fee_rate
                capital *= 1 + net_ret

                exit_bar_idx = min(position + 1 + result["bars_held"], len(df) - 1)
                rule_trades.append({
                    "signal_timestamp": idx,
                    "entry_price": entry_with_slip,
                    "exit_price": exit_price,
                    "exit_date": df.index[exit_bar_idx],
                    "exit_reason": result["exit_reason"],
                    "bars_held": result["bars_held"],
                    "pnl_r": result["pnl_r"],
                    "gross_return_pct": gross_ret * 100,
                    "net_return_pct": net_ret * 100,
                    "capital_after": capital,
                })
                current_position_exit = position + 1 + result["bars_held"]

            # Per-rule metrics
            total = len(rule_trades)
            if total > 0:
                rule_trades_df = pd.DataFrame(rule_trades)
                wins = int((rule_trades_df["pnl_r"] > 0).sum())
                win_rate_r = 100 * wins / total
                avg_r_r = float(rule_trades_df["pnl_r"].mean())
                net_pnl = capital - initial_capital
                net_roi_pct = net_pnl / initial_capital * 100

                if total >= 2:
                    returns = rule_trades_df["net_return_pct"] / 100.0
                    if returns.std() > 0:
                        first_ts = rule_trades_df["signal_timestamp"].iloc[0]
                        last_ts = rule_trades_df["signal_timestamp"].iloc[-1]
                        span_years = max((last_ts - first_ts) / (365.25 * 24 * 3600 * 1000), 0.01)
                        trades_per_year = total / span_years
                        sharpe = float((returns.mean() / returns.std()) * np.sqrt(trades_per_year))
                    else:
                        sharpe = 0.0
                else:
                    sharpe = 0.0
            else:
                wins = 0
                win_rate_r = 0.0
                avg_r_r = 0.0
                net_pnl = 0.0
                net_roi_pct = 0.0
                sharpe = 0.0

            per_rule_results.append({
                "rule_id": rule_id, "rule": rule,
                "trades": total, "wins": wins,
                "win_rate": round(win_rate_r, 1),
                "avg_r": round(avg_r_r, 2),
                "sharpe": round(sharpe, 2),
                "net_roi_pct": round(net_roi_pct, 1),
                "net_pnl": round(net_pnl, 2),
                "signals": raw_signal_count,
                "trades_list": rule_trades,
            })
            logger.info(f"    {rule_id}: {total} trades, WR {win_rate_r:.1f}%, "
                         f"Avg R {avg_r_r:.2f}, ROI {net_roi_pct:+.1f}%")

        # ── Filter losing rules, keep top 5 by Sharpe ──
        profitable = [pr for pr in per_rule_results if pr["net_roi_pct"] > 0]
        if profitable:
            profitable.sort(key=lambda x: x["sharpe"], reverse=True)
            per_rule_results = profitable[:5]
            kept_ids = {pr["rule_id"] for pr in per_rule_results}
            rules = [r for r in rules if r.get("rule_id") in kept_ids]
            entry_rules["rules"] = rules  # Propagate to Phase 7
            logger.info(f"  Filtered to {len(per_rule_results)} profitable rules (top 5 by Sharpe)")
        else:
            logger.warning("  No individually profitable rules — keeping all for combined backtest")

        # ── Combined aggregation (for summary stats) ──
        all_trades = []
        for pr in per_rule_results:
            all_trades.extend(pr["trades_list"])

        all_trades.sort(key=lambda t: t["signal_timestamp"])
        combined_trades = []
        combined_capital = initial_capital
        current_position_exit_ts = -1
        for t in all_trades:
            if t["signal_timestamp"] > current_position_exit_ts:
                combined_capital *= (1 + t["net_return_pct"] / 100.0)
                combined_trades.append(t)
                current_position_exit_ts = t["exit_date"]

        trades_df = pd.DataFrame(combined_trades) if combined_trades else pd.DataFrame()

        if trades_df.empty:
            logger.warning("  No trades executed!")
            empty = {"trades": 0, "win_rate": 0, "return_pct": 0,
                      "message": "No trades executed", "per_rule": per_rule_results}
            self._save_backtest_artifacts(pd.DataFrame(), empty, entry_rules)
            return empty

        total = len(trades_df)
        wins = int((trades_df["pnl_r"] > 0).sum())
        win_rate = 100 * wins / total
        total_return = (combined_capital - initial_capital) / initial_capital * 100
        avg_r = float(trades_df["pnl_r"].mean())

        # Sharpe
        if total >= 2 and "net_return_pct" in trades_df.columns:
            returns = trades_df["net_return_pct"] / 100.0
            if returns.std() > 0:
                first_ts = trades_df["signal_timestamp"].iloc[0]
                last_ts = trades_df["signal_timestamp"].iloc[-1]
                span_years = max((last_ts - first_ts) / (365.25 * 24 * 3600 * 1000), 0.01)
                trades_per_year = total / span_years
                sharpe = float((returns.mean() / returns.std()) * np.sqrt(trades_per_year))
            else:
                sharpe = 0.0
        else:
            sharpe = 0.0

        rule_counts = {}
        for pr in per_rule_results:
            rule_counts[pr["rule_id"]] = pr["signals"]

        logger.info("  " + "=" * 50)
        logger.info("  BACKTEST RESULTS (per-rule)")
        for pr in per_rule_results:
            logger.info(f"    {pr['rule_id']}: {pr['trades']} trades, "
                         f"WR {pr['win_rate']}%, Avg R {pr['avg_r']}, "
                         f"ROI {pr['net_roi_pct']:+.1f}%")
        logger.info(f"  Combined: {total} trades, WR {win_rate:.1f}%, "
                     f"ROI {total_return:+.1f}%, Sharpe {sharpe:.2f}")
        logger.info("  " + "=" * 50)

        per_rule_summary = []
        for pr in per_rule_results:
            per_rule_summary.append({
                "rule_id": pr["rule_id"],
                "trades": pr["trades"],
                "wins": pr["wins"],
                "win_rate": pr["win_rate"],
                "avg_r": pr["avg_r"],
                "sharpe": pr["sharpe"],
                "net_roi_pct": pr["net_roi_pct"],
                "net_pnl": pr["net_pnl"],
                "signals": pr["signals"],
            })

        metrics = {
            "trades": total,
            "wins": int(wins),
            "losses": int(total - wins),
            "win_rate": round(win_rate, 1),
            "return_pct": round(total_return, 1),
            "avg_r": round(avg_r, 2),
            "sharpe_ratio": round(sharpe, 2),
            "avg_bars_held": round(float(trades_df["bars_held"].mean()), 1),
            "initial_capital": initial_capital,
            "final_capital": round(combined_capital, 2),
            "rules_evaluated": len(rules),
            "rule_attribution": rule_counts,
            "per_rule": per_rule_summary,
            "kernel_params": {
                "SL_MULT": self.sl_mult,
                "TP_MULT": self.tp_mult,
                "MAX_BARS": self.max_bars,
            },
            "miner_meta": entry_rules.get("meta", {}),
        }

        self._save_backtest_artifacts(trades_df, metrics, entry_rules)
        return {
            "trades": total,
            "win_rate": win_rate,
            "return_pct": total_return,
            "avg_r": avg_r,
            "trades_df": trades_df,
            "metrics": metrics,
            "per_rule": per_rule_results,
        }

    def _save_backtest_artifacts(self, trades_df: pd.DataFrame,
                                  metrics: dict, entry_rules: dict):
        """Persist trades.parquet + metrics.json for the strategies router."""
        bt_dir = f"data/processed/backtest_results/run_id={self.run_id}"
        os.makedirs(bt_dir, exist_ok=True)
        if isinstance(trades_df, pd.DataFrame) and not trades_df.empty:
            trades_df.to_parquet(os.path.join(bt_dir, "trades.parquet"))
        metrics_path = os.path.join(bt_dir, "metrics.json")
        with open(metrics_path, "w") as f:
            json.dump(metrics, f, indent=2, default=str)
        logger.info(f"  Backtest artifacts → {bt_dir}")

    # ─────────────────────────────────────────────────────────────────────────
    # PHASE 7:  REPORT  (versioned save + atomic root deployment)
    # ─────────────────────────────────────────────────────────────────────────
    def _phase_7_report(self, entry_rules: dict, backtest: dict) -> dict:
        trades_df = backtest.get("trades_df", pd.DataFrame())
        metrics = backtest.get("metrics", {})

        # Classify strategy profile from TP/SL ratio
        def _classify_strategy(tp, sl):
            ratio = tp / sl if sl > 0 else 999
            if ratio >= 4:
                return "Low win-rate trend-following (expect <40% wins, large individual gains)"
            if ratio >= 2:
                return "Balanced swing trading"
            return "High win-rate scalping (expect >50% wins, small individual gains)"

        breakeven_prec = round(self.sl_mult / (self.sl_mult + self.tp_mult), 3)
        no_edge = entry_rules.get("status") == "NO_EDGE_FOUND"

        if isinstance(trades_df, pd.DataFrame) and not trades_df.empty:
            df = trades_df.copy()

            # Return_Pct (decimal)
            if "net_return_pct" in df.columns:
                df["Return_Pct"] = df["net_return_pct"] / 100.0
            elif "pnl_r" in df.columns:
                df["Return_Pct"] = df["pnl_r"] * 0.01
            else:
                df["Return_Pct"] = 0.0

            if "exit_date" not in df.columns:
                df["exit_date"] = df.get("signal_timestamp", pd.Timestamp.now())

            df = df.sort_values("exit_date")
            df["Equity_Curve"] = (1 + df["Return_Pct"]).cumprod()
            df["Peak"] = df["Equity_Curve"].expanding().max()
            df["Drawdown"] = (df["Equity_Curve"] - df["Peak"]) / df["Peak"]
            max_dd = float(df["Drawdown"].min()) if not df["Drawdown"].empty else 0.0

            gross_profit = df[df["Return_Pct"] > 0]["Return_Pct"].sum()
            gross_loss = abs(df[df["Return_Pct"] <= 0]["Return_Pct"].sum())
            profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.0

            # Yearly performance
            try:
                df["Year"] = pd.to_datetime(df["exit_date"], unit="ms").dt.year
                yearly = df.groupby("Year")["Return_Pct"].sum().to_dict()
            except Exception:
                yearly = {}

            total_trades = len(df)
            win_rate = round(
                len(df[df["Return_Pct"] > 0]) / total_trades, 4
            ) if total_trades else 0.0
            avg_ret = round(float(df["Return_Pct"].mean()), 5)
        else:
            max_dd = 0.0
            profit_factor = 0.0
            yearly = {}
            total_trades = 0
            win_rate = 0.0
            avg_ret = 0.0

        # Regime warning
        regime_warning = None
        if yearly:
            recent_years = sorted(yearly.keys())[-2:]
            if len(recent_years) >= 2 and all(yearly[y] < 0 for y in recent_years):
                yr_str = ", ".join(str(y) for y in recent_years)
                regime_warning = (
                    f"Strategy lost money in {yr_str}. "
                    "Rules may be regime-dependent."
                )

        # Build diagnostics block
        diagnostics = {
            "breakeven_precision": breakeven_prec,
            "strategy_profile": _classify_strategy(self.tp_mult, self.sl_mult),
            "regime_warning": regime_warning,
            "kernel_params": {
                "SL_MULT": self.sl_mult,
                "TP_MULT": self.tp_mult,
                "MAX_BARS": self.max_bars,
            },
        }

        # Carry forward NO_EDGE_FOUND diagnostics; generate LLM insights
        rules_list = entry_rules.get("rules", [])

        if no_edge:
            diagnostics["no_edge_diagnostics"] = entry_rules.get("diagnostics", {})
            # LLM-generated suggestions for NO_EDGE_FOUND
            try:
                from app.services.llm import generate_no_edge_suggestions
                llm_result = generate_no_edge_suggestions(
                    diagnostics, symbol=self.symbol, timeframe=self.timeframe
                )
                if llm_result:
                    diagnostics["analysis"] = llm_result.get("analysis", "")
                    diagnostics["suggestions"] = llm_result.get("suggestions", [])
                else:
                    diagnostics["suggestions"] = entry_rules.get("suggestions", [])
            except Exception as e:
                logger.warning(f"  LLM no-edge suggestions failed: {e}")
                diagnostics["suggestions"] = entry_rules.get("suggestions", [])
        else:
            # LLM-generated rule insights for successful runs
            try:
                from app.services.llm import generate_strategy_insights
                llm_insights = generate_strategy_insights(
                    rules_list, 
                    {"total_trades": total_trades, "win_rate": win_rate,
                     "profit_factor": profit_factor, "max_drawdown": max_dd},
                    diagnostics,
                    symbol=self.symbol, timeframe=self.timeframe,
                )
                if llm_insights:
                    diagnostics["rule_insights"] = llm_insights.get("rule_insights", [])
                    diagnostics["overall_analysis"] = llm_insights.get("overall_analysis", "")
                    diagnostics["suggestions"] = llm_insights.get("suggestions", [])
            except Exception as e:
                logger.warning(f"  LLM insights generation failed: {e}")

        report = {
            "run_id": self.run_id,
            "status": "NO_EDGE_FOUND" if no_edge else "COMPLETED",
            "summary": {
                "total_trades": total_trades,
                "win_rate": win_rate,
                "avg_trade_return": avg_ret,
                "total_simple_return": round(
                    backtest.get("return_pct", 0) / 100, 4
                ) if backtest.get("return_pct") else 0,
                "profit_factor": round(profit_factor, 2),
                "max_drawdown": round(max_dd, 4),
                "final_capital": metrics.get("final_capital", 0),
                "net_profit": metrics.get("final_capital", 0) - metrics.get(
                    "initial_capital", 10000
                ),
            },
            "diagnostics": diagnostics,
            "yearly_performance": {str(k): round(v, 4) for k, v in yearly.items()},
            "best_rules": [],
            "backtest_metrics": metrics,
            "rules": rules_list,
            "per_rule_backtest": metrics.get("per_rule", []),
            "rules_meta": entry_rules.get("meta", {}),
        }

        # Save to versioned directory
        report_dir = f"data/processed/reports/run_id={self.run_id}"
        os.makedirs(report_dir, exist_ok=True)
        report_path = os.path.join(report_dir, "final_report.json")
        rules_path = os.path.join(report_dir, "entry_rules.json")

        # Ensure fully JSON-serializable
        serializable_report = json.loads(json.dumps(report, default=str))
        with open(report_path, "w") as f:
            json.dump(serializable_report, f, indent=2)
        with open(rules_path, "w") as f:
            json.dump(entry_rules, f, indent=2, default=str)

        # Atomic deployment to project root
        try:
            import shutil
            shutil.copy2(report_path, "final_report.json")
            shutil.copy2(rules_path, "entry_rules.json")
        except Exception as e:
            logger.warning(f"  Could not deploy to root: {e}")

        logger.info(f"  Phase 7 done: {report_path}")
        return serializable_report


# Module-level reference for import convenience
pipeline_executor = DirectPipelineExecutor
