# OpenFlux Pipeline: Complete Technical Reference

**Version:** 6.4.0 (Correctness & Coherence)  
**Last Updated:** February 24, 2026  
**Documentation Level:** Extreme Detail — Full Data Flow with Code, Math & API

---

## Table of Contents

1. [Executive Overview](#1-executive-overview)
   - [1.1 The Separation of Times Principle](#11-the-separation-of-times-principle)
2. [Architecture & Data Flow](#2-architecture--data-flow)
3. [Phase 1: Data Ingestion](#3-phase-1-data-ingestion)
4. [Phase 2: Observer (Feature Engineering)](#4-phase-2-observer-feature-engineering)
5. [Phase 3: Oracle (Labeling)](#5-phase-3-oracle-labeling)
6. [Phase 4: Sampling (Dataset Construction)](#6-phase-4-sampling-dataset-construction)
7. [Phase 5: Miner (Rule Extraction)](#7-phase-5-miner-rule-extraction)
8. [Phase 6: Backtest (Validation)](#8-phase-6-backtest-validation)
9. [Phase 7: Reporting (Atomic Deployment)](#9-phase-7-reporting-atomic-deployment)
10. [Shared Logic Kernel](#10-shared-logic-kernel)
11. [Frontend Integration & REST API Flow](#11-frontend-integration--rest-api-flow)
12. [API Reference](#10-api-reference)
13. [File System Outputs](#11-file-system-outputs)
14. [Configuration Reference](#12-configuration-reference)

---

## 1. Executive Overview

OpenFlux is a **chat-based crypto strategy mining platform** that uses machine learning to extract human-readable trading rules from historical data. The system:

1. **Ingests** OHLCV and Funding Rate data from exchanges
2. **Generates** stationary, normalized features (RSI, ATR, Z-Scores)
3. **Labels** EVERY bar using a coherent unbiased Oracle (no pre-selection)
4. **Mines** patterns using **Binned Consensus** (Quintiles) + logic simplification to produce canonical IF-THEN rules
5. **Validates** rules via backtesting with the exact same kernel used for labeling
6. **Reports** results using **Atomic Deployment**, ensuring project-root files only update on success.

**Core Philosophy: "Coherence via Shared Kernel"**  
The logic that labels training data (Oracle) must be mathematically identical to the logic that validates performance (Backtest). This is enforced via the `shared/kernel.py` — a single `simulate_trade_outcome()` function used by both phases.

> **Version 4.0.0 Key Change:** Removed ZigZag-based pre-selection. The Oracle now labels EVERY bar, eliminating selection bias.
> **Version 6.1.0 Key Change:** Introduced Binned Mining (Quintiles) and Logic Simplification to ensure rules are structurally sound and non-redundant. Added Atomic Deployment for reporting.
> **Version 6.2.0 Key Change:** Added **Signal Deduplication** via Jaccard Similarity. This ensures that final rule sets are diverse and do not contain redundant overlapping signals.
> **Version 6.2.1 Key Change:** Upgraded to **Two-Stage Deduplication**. Stage 1 ensures **Feature-Set Uniqueness** (one rule per indicator combination). Stage 2 applies a tightened **Jaccard similarity filter (0.75)**.
> **Version 6.3.0 Key Change:** Implemented **Strict Holdout Validation** (rules must exceed `min_precision` on invisible holdout data) and **Quality-First Deduplication** (preferring high-precision rules over shorter conditions).
> **Version 6.4.0 Critical Fixes:** **(1)** Fixed **Funding Rate Cache Corruption** (OHLCV saved before merge to prevent duplicate columns). **(2)** Fixed **`pnl_r` Calculation** for TP exits (now correctly returns `TP_MULT / SL_MULT` instead of raw `TP_MULT`). **(3)** Enforced **Oracle/Backtest `max_bars` Coherence** (both now require exactly `max_bars` future data). **(4)** Added **Deterministic Binning** (`random_state=42` to `KBinsDiscretizer`). **(5)** Implemented **Profitable Rule Filtering** (only profitable rules kept, capped at top 5 by Sharpe ratio).

---

## 1.1 The Separation of Times Principle

> **The single most important design principle in OpenFlux.**  
> This prevents **lookahead bias** and **repainting** — the two deadly sins of backtesting.

### The Problem

In trading backtests, it's tempting to use future information when making past decisions. For example:

- Using tomorrow's closing price to decide today's entry
- Knowing a ZigZag pivot point that only becomes visible 3 bars later
- Computing RSI on a window that includes future data

Any such "future leakage" makes the backtest artificially profitable but **worthless in live trading**.

### The Solution: Two Separate Worlds

```
┌─────────────────────────────────────────────────────────────────────────┐
│               THE SEPARATION OF TIMES PRINCIPLE                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  THE OBSERVER (X) — Features                                    │   │
│   │  ─────────────────────────────                                  │   │
│   │  • CAN ONLY SEE: Past and Present                               │   │
│   │  • PURPOSE: What a trader could see at decision time            │   │
│   │  • CONSTRAINT: Strict causality, no future lookahead            │   │
│   │  • EXAMPLES: RSI, ATR, Volume Ratio, Z-Scores                   │   │
│   │  • USED IN: Phase 2 (Feature Engineering)                       │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  THE ORACLE (Y) — Labels                                        │   │
│   │  ─────────────────────────────                                  │   │
│   │  • CAN SEE: Future (by design)                                  │   │
│   │  • PURPOSE: What actually happened after the decision           │   │
│   │  • USE CASE: Define ideal entry points for supervised learning  │   │
│   │  • EXAMPLES: Survival checks, trade outcomes                    │   │
│   │  • USED IN: Phase 3 (Oracle Labeling)                           │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  THE MINER — Pattern Discovery                                  │   │
│   │  ─────────────────────────────                                  │   │
│   │  • INPUT: Observer features (X) + Oracle labels (Y)             │   │
│   │  • OUTPUT: IF-THEN rules mapping X → Y                          │   │
│   │  • CONSTRAINT: Rules only reference Observer features           │   │
│   │  • USED IN: Phase 5 (Rule Extraction)                           │   │
│   └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│   ⚠️  AT RUNTIME (LIVE TRADING):                                        │
│       The Oracle does NOT exist.                                        │
│       Only Observer features are available.                             │
│       Rules make decisions using PAST DATA ONLY.                        │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Implementation Guarantees

| Component              | Temporal Access   | Enforced By                                  |
| ---------------------- | ----------------- | -------------------------------------------- |
| **Phase 2 (Observer)** | Past only         | Rolling windows use `min_periods`, no shifts |
| **Phase 3 (Oracle)**   | Future allowed    | Kernel simulates future candles (TP/SL/time) |
| **Phase 5 (Miner)**    | Past only         | OHLCV columns dropped from feature set       |
| **Phase 6 (Backtest)** | Causal simulation | Entry at `Open[t+1]`, not `Close[t]`         |

### Code Evidence

**Observer (No Future Leak):**

```python
# phase_2_observer.py — All features use ONLY past data
df['RSI_14'] = RSIIndicator(close=df['close'], window=14).rsi()  # Rolling, no lookahead
df['SMA_50'] = df['close'].rolling(window=50, min_periods=50).mean()  # Requires 50 bars of PAST data
df['ATR_14'] = atr.average_true_range()  # Standard lagging indicator
```

**Oracle (Intentionally Uses Future):**

```python
# phase_3_oracle.py — Uses future candles via shared kernel
entry_price = df.iloc[position + 1]['open']
future = df.iloc[position + 2 : position + 2 + MAX_BARS][['open','high','low','close']]

result = simulate_trade_outcome(
  entry_price=entry_price,
  atr_value=atr,
  future_candles=future
)
```

**Backtest (Causal Execution):**

```python
# phase_3_oracle.py / phase_6_backtest.py — Entry happens at NEXT bar's open
entry_idx = signal_idx + 1  # Signal on bar t, entry at bar t+1
entry_price = df.iloc[entry_idx]['open']  # NOT the close of signal bar!
```

### Why This Matters

Without Separation of Times, a backtest can show 90%+ win rates by accidentally:

1. **Entering at Close instead of Next Open** — Getting the perfect close price is impossible in reality
2. **Using features that peek ahead** — A smoothed indicator that uses future points
3. **Labeling with confirmed pivots** — Knowing exactly where the bottom was

OpenFlux eliminates these by design. The rules extracted by the Miner can ONLY reference Observer features, which can ONLY see the past.

## 2. Architecture & Data Flow

### System Architecture (v6.4.0: Direct Execution Model)

OpenFlux uses a **FastAPI + Direct Execution** model. Each pipeline run is completely isolated with a unique `run_id`, and results are committed to both the database and atomically deployed to root files (success-only).

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                      OPENFLUX END-TO-END ARCHITECTURE                           │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  FRONTEND (React/TypeScript)                 BACKEND (Python/FastAPI)           │
│  ─────────────────────────────                ──────────────────────────         │
│  • KernelPanel (Config)                      • app/routers/chats.py             │
│  • ChatPanel (Messages)                      • app/routers/strategies.py        │
│  • Dashboard (Metrics/Charts)       HTTP     • app/services/pipeline_executor   │
│  • SettingsModal             ◄──────────►    • DirectPipelineExecutor (7 phases)│
│  (research-terminal/)                        • SQLModel ORM (Chat, Message, etc) │
│                                                                                  │
│                                              Background Thread Pool             │
│                                              ─────────────────────────          │
│                                              threading.Thread() per run         │
│                                              Isolated DB sessions               │
│                                              run_id-tagged outputs              │
│                                                                                  │
│                            Isolated Sandbox              Atomic Deployment       │
│                            ──────────────────            ───────────────────      │
│                            data/processed/               final_report.json (root) │
│                            ├─ features_matrix/          entry_rules.json (root)   │
│                            ├─ training_labels/          (only on success)        │
│                            ├─ entry_rules/                                       │
│                            ├─ backtest_results/                                  │
│                            └─ reports/                                          │
│                            (all tagged with run_id)                             │
└──────────────────────────────────────────────────────────────────────────────────┘
```

### Execution Flow (Chat Message → Pipeline Run)

```
1. FRONTEND SENDS CONFIG + INTENT
   POST /api/chats/{chat_id}/message
   Body: {text: "mine BTC 4h", custom_config: {sl_mult: 1.5, tp_mult: 4.0, ...}}
   
2. BACKEND: LLM PARSING (Synchronous, <1s)
   parse_user_intent(text, history, config) → Intent(action="RUN_STRATEGY", ...)
   
3. BACKEND: STRATEGY RECORD CREATED
   INSERT INTO strategy (id, run_id, status, config_json, created_at)
   run_id = str(uuid.uuid4())[:8]  # e.g., "a1b2c3d4"
   status = "RUNNING"
   
4. HTTP RESPONSE RETURNED (Fast)
   {strategy_id: 1, run_id: "a1b2c3d4", status: "RUNNING"}
   
5. BACKGROUND THREAD SPAWNED
   _run_pipeline_background(strategy_id=1, config={...})
   • New thread with isolated DB Session
   • Main request completes immediately
   • Pipeline executes asynchronously (2-30 mins depending on symbol/timeframe)
   
6. PIPELINE EXECUTES (7 Phases, Sequential)
   DirectPipelineExecutor(config, run_id="a1b2c3d4").run()
   Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5 → Phase 6 → Phase 7
   
7. OUTPUTS SAVED TO SANDBOX (run_id-specific directories)
   data/processed/entry_rules/run_id=a1b2c3d4/
   data/processed/backtest_results/run_id=a1b2c3d4/
   data/processed/reports/run_id=a1b2c3d4/final_report.json
   Strategy DB updated: status="COMPLETED", result_path="..."
   
8. ATOMIC DEPLOYMENT (SUCCESS ONLY)
   if result.status == "COMPLETED":
       shutil.copy("data/processed/reports/run_id=a1b2c3d4/final_report.json", 
                   "./final_report.json")  # Root
       shutil.copy("data/processed/entry_rules/run_id=a1b2c3d4/rules.json", 
                   "./entry_rules.json")   # Root
   else:
       # Failure: root files are untouched (previous results preserved)
   
9. FRONTEND POLLS STATUS (Polling Loop)
   Every 1 second:
     GET /api/strategies/{strategy_id}/status
     → {status: "RUNNING", progress: 45%, current_step: "Backtesting"}
   
10. FRONTEND FETCHES RESULTS (when status == "COMPLETED")
    GET /api/strategies/{strategy_id}/results
    GET /api/strategies/{strategy_id}/viz/all
    → Renders rules, equity curve, trade markers
```

### The "Sandbox" Model: Isolated Runs

**Key Design:** Every pipeline run is completely isolated from others with a unique `run_id`.

**Benefits:**
- ✅ **No collisions** — Two concurrent runs don't overwrite each other
- ✅ **Easy rollback** — Failed run's artifacts stay in its directory
- ✅ **Atomic root** — Root files only update on success
- ✅ **Audit trail** — All historical runs preserved
- ✅ **Reproducibility** — Any run can be re-fetched or re-run

**Example: Two Concurrent Runs**
```
Time │ Run A (BTC 4h)           │ Run B (ETH 1h)      │ Root Files (Atomic)
─────┼──────────────────────────┼─────────────────────┼────────────────────
0:00 │ Start (run_id=abc123)    │                     │
0:02 │ Phase 1-4 (Data+Features)│ Start (run_id=def456│
0:04 │ Phase 5 (Mining)         │ Phase 1-3           │
0:06 │ Phase 6 (Backtest)       │ Phase 4-5           │
0:08 │ ✓ Phase 7 (Report)       │ Phase 6             │
     │ → Saves to run_id=abc/   │                     │
     │ ✓ ATOMIC COPY SUCCESS    │                     │ ← final_report.json (from abc)
     │   Status: COMPLETED      │                     │ ← entry_rules.json (from abc)
0:10 │                          │ ✓ Phase 7 (Report)  │
     │                          │ → Saves to run_id=def/
     │                          │ ✓ ATOMIC COPY       │ ← final_report.json (from def)
     │                          │   Status: COMPLETED │ ← entry_rules.json (from def)
```

### Frontend Polling Pattern

The frontend uses **polling** (no WebSockets) to track progress:

```typescript
// research-terminal/src/lib/api.ts
const pollStatus = async (strategyId: number) => {
  while (true) {
    const response = await fetch(`/api/strategies/${strategyId}/status`);
    const {status, progress, current_step} = await response.json();
    
    // Update UI with progress
    console.log(`${current_step}... ${progress}%`);
    
    if (status === "COMPLETED" || status === "FAILED") break;
    
    await sleep(1000);  // Poll every 1 second
  }
  
  // Fetch full results when done
  return await fetch(`/api/strategies/${strategyId}/results`).then(r => r.json());
};
```

**Why Polling?**
- ✅ Simple (no WebSocket server)
- ✅ Resilient (works across browser refreshes)
- ✅ Status is in database (persisted)

---

**Key Constants (from `shared/kernel.py`):**

```python
SL_MULT = 1.5       # Stop Loss distance in ATR units
TP_MULT = 4.0       # Take Profit distance in ATR units
MAX_BARS = 72       # Maximum duration before Time Stop
ATR_PERIOD = 14     # Period for volatility calculation
EXECUTION = 'Next Open'  # Entry occurs at Open[t+1]
```

---

## 3. Phase 1: Data Ingestion

### Source File

`app/services/pipeline_executor.py` — `_phase_1_ingest()` method

### Trigger

- **REST API:** `POST /api/chats/{chat_id}/message`
  - LLM parses intent, creates Strategy record
  - Background thread spawned calling `_run_pipeline_background()`
  - `DirectPipelineExecutor(config, run_id).run()` executes all phases sequentially
  - Phase 1 starts first in execution order
- **Direct Python:** Call `executor.run()` directly in application code

### Input

- **User Configuration:** Symbol, Timeframe, Exchange, Days Back (from KernelPanel)

### Configuration (`DataConfig`)

```python
class DataConfig(Config):
    symbol: str = "BTC/USDT"
    timeframe: str = "4h"
    exchange_id: str = "binance"
    limit: int = 1000          # Candles per request
    days_back: int = 365 * 2   # 2 years of history
    include_funding_rates: bool = True
    funding_z_score_days: int = 20
```

### Logic

1. **Incremental Loading:**
   - Check for existing cached data at `data/raw/crypto/{exchange}_{symbol}_{timeframe}.parquet`
   - If exists, fetch only new data since last timestamp
   - If not, fetch full history based on `days_back`

2. **CCXT Pagination:**

   ```python
   def fetch_ccxt_history(exchange, symbol, timeframe, since_ms, limit):
       all_ohlcv = []
       while True:
           ohlcv = exchange.fetch_ohlcv(symbol, timeframe, since=since_ms, limit=limit)
           if not ohlcv: break
           all_ohlcv.extend(ohlcv)
           since_ms = ohlcv[-1][0] + 1
           exchange.sleep(exchange.rateLimit / 1000)  # Rate limit respect
       return all_ohlcv
   ```

3. **Funding Rate Integration (Optional):**
   - Fetches perpetual funding rates from `funding_rates.py`
   - **Critical (v6.4.0):** OHLCV cache is saved **before** funding rate merge to prevent corruption
   - Any stale `fundingRate` column from previous runs is dropped before merging
   - Merges into OHLCV via time-based forward fill
   - Calculates `Funding_Z` using rolling Z-Score
   
   **Bug Fix (v6.4.0):** Previous versions saved the cached OHLCV **after** funding rate `merge_asof`, causing duplicate `fundingRate_x` / `fundingRate_y` columns on subsequent runs. Now the clean OHLCV (without `fundingRate`) is cached first, preventing this issue.

### Output

| Column        | Type     | Description                       |
| ------------- | -------- | --------------------------------- |
| `timestamp`   | int64    | Unix timestamp in milliseconds    |
| `datetime`    | datetime | Human-readable UTC datetime       |
| `open`        | float64  | Opening price                     |
| `high`        | float64  | High price                        |
| `low`         | float64  | Low price                         |
| `close`       | float64  | Closing price                     |
| `volume`      | float64  | Trading volume                    |
| `fundingRate` | float64  | Funding rate (if enabled)         |
| `Funding_Z`   | float64  | Funding rate Z-Score (if enabled) |

### File Output

- **Path:** `data/raw/crypto/{exchange}_{symbol}_{timeframe}.parquet`
- **Format:** Apache Parquet

---

## 4. Phase 2: Observer (Feature Engineering)

### Source File

`app/services/pipeline_executor.py` — `_phase_2_observer()` method

### Trigger

- **Sequential Execution:** Runs immediately after Phase 1 completes within the same `DirectPipelineExecutor.run()` call
- **Same Thread:** Executes in the background thread that was spawned by the REST API

### Input

- `raw_crypto_ohlcv` DataFrame from Phase 1

### Configuration (`FeatureConfig`)

```python
class FeatureConfig(Config):
    rsi_period: int = 14
    funding_ema_period: int = 169
    funding_std_period: int = 169
    sma_50_period: int = 50
    sma_200_period: int = 200
    atr_period: int = 14
    volume_ma_period: int = 20
    lookback_for_low: int = 50
```

### Features (9 Total)

| Feature      | Formula/Logic                       | Range    | Purpose                        |
| ------------ | ----------------------------------- | -------- | ------------------------------ |
| `RSI_14`     | Standard RSI (14-period)            | [0, 100] | Momentum/Oversold              |
| `Funding_Z`  | `(FR - EMA₁₆₉) / StdDev₁₆₉`         | [-∞, +∞] | Sentiment/Leverage             |
| `Z_SMA50`    | Rolling Z-Score from 50-bar mean    | [-∞, +∞] | Short-term trend position      |
| `Z_SMA200`   | Rolling Z-Score from 200-bar mean   | [-∞, +∞] | Long-term regime               |
| `ATR_14`     | Average True Range (14-period)      | [0, +∞]  | Kernel risk sizing (not mined) |
| `ATR_Ratio`  | `ATR_14 / Close`                    | [0, 1]   | Normalized volatility          |
| `Vol_Ratio`  | `Volume / SMA₂₀(Volume)`            | [0, +∞]  | Volume strength                |
| `New_50_Low` | `1 if Low == min(Low[-50:]) else 0` | {0, 1}   | Capitulation detector          |
| `Is_Weekend` | `1 if Saturday or Sunday else 0`    | {0, 1}   | Time seasonality               |

### Key Mathematics

**Z-Score Calculation:**
$$Z = \frac{Value - Mean_{window}}{StdDev_{window}}$$

```python
def calculate_z_score(series: pd.Series, window: int = 200) -> pd.Series:
    rolling = series.rolling(window=window, min_periods=1)
    mean = rolling.mean()
    std = rolling.std()
    z_score = np.where((std > 0) & (~std.isna()), (series - mean) / std, 0.0)
    return pd.Series(z_score, index=series.index)
```

**Funding Z-Score (Sentiment):**

```python
def calculate_funding_z_score(funding_rate, ema_period=169, std_period=169):
    ema_funding = funding_rate.ewm(span=ema_period, adjust=False).mean()
    std_funding = funding_rate.rolling(window=std_period, min_periods=1).std()
    z_score = (funding_rate - ema_funding) / std_funding
    return z_score
```

### Output Schema

| Column       | Kept From | Purpose                        |
| ------------ | --------- | ------------------------------ |
| `timestamp`  | Metadata  | Time alignment                 |
| `datetime`   | Metadata  | Human-readable time            |
| `open`       | OHLCV     | For downstream labeling        |
| `high`       | OHLCV     | For downstream labeling        |
| `low`        | OHLCV     | For downstream labeling        |
| `close`      | OHLCV     | For downstream labeling        |
| `volume`     | OHLCV     | For downstream labeling        |
| `RSI_14`     | Feature   | ML input                       |
| `Funding_Z`  | Feature   | ML input                       |
| `Z_SMA50`    | Feature   | ML input                       |
| `Z_SMA200`   | Feature   | ML input                       |
| `ATR_14`     | Feature   | Kernel risk sizing (not mined) |
| `ATR_Ratio`  | Feature   | ML input                       |
| `Vol_Ratio`  | Feature   | ML input                       |
| `New_50_Low` | Feature   | ML input                       |
| `Is_Weekend` | Feature   | ML input                       |

### File Output

- **Path:** `data/processed/features_matrix/run_id={run_id}/data.parquet`

---

## 5. Phase 3: Oracle (Labeling)

### Source File

`app/services/pipeline_executor.py` — `_phase_3_oracle()` method

### Trigger

- **Sequential Execution:** Runs after Phase 2 completes within `DirectPipelineExecutor.run()`
- **Same Thread:** Continues in the background thread

### Input

- `raw_crypto_ohlcv` (future candles for kernel simulation)
- `features_matrix` (features + ATR for risk sizing)

### Configuration (`OracleConfig`)

```python
class OracleConfig(Config):
    timeframe: str = "4h"
```

### Logic Overview

```
┌────────────────────────────────────────────────────────────────────┐
│                    ORACLE LABELING PIPELINE                        │
├────────────────────────────────────────────────────────────────────┤
│                                                                    │
│   Step 1: ALIGN DATA                                              │
│   ─────────────────────────                                      │
│   - Match OHLCV bars to feature rows by timestamp                  │
│   - Require ATR_14 on the signal bar                               │
│                                                                    │
│   Step 2: CAUSAL ENTRY PRICE                                      │
│   ─────────────────────────                                      │
│   - Entry = Open[t+1] (Separation of Times)                        │
│                                                                    │
│   Step 3: KERNEL SIMULATION                                       │
│   ───────────────────────                                       │
│   - Feed future candles into simulate_trade_outcome()              │
│   - Uses SL_MULT, TP_MULT, MAX_BARS (shared kernel)                │
│                                                                    │
│   Step 4: LABEL OUTPUT                                            │
│   ───────────────────                                            │
│   - Label = 1 (TP), 0 (SL or time < 0.5R)                          │
│   - Records pnl_r, exit_reason, bars_held, entry_price, exit_price │
│                                                                    │
│   Step 5: SKIP INVALID                                            │
│   ──────────────────                                            │
│   - Drop bars with invalid ATR or insufficient future candles      │
│   - **v6.4.0 Coherence:** Bars without EXACTLY max_bars future     │
│     data are skipped (matches Backtest strictness)                 │
│                                                                    │
└────────────────────────────────────────────────────────────────────┘
```

### Key Mathematics

**Stop Loss / Take Profit:**
$$SL = Entry - (ATR_{signal} \times SL\_MULT)$$
$$TP = Entry + (ATR_{signal} \times TP\_MULT)$$

**R-Multiple for TP Exit (v6.4.0 Fix):**
$$pnl\_r = \frac{TP\_MULT}{SL\_MULT}$$

Previous versions incorrectly returned `pnl_r = TP_MULT` for TP exits. For `SL=1.0, TP=3.0`, both versions return `3.0R` (correct). But for `SL=1.5, TP=4.0`, v6.3.0 returned `4.0R` (incorrect) while v6.4.0 returns `2.67R` (correct).

**Time Stop Outcome:**
$$Outcome = 1 \text{ if } pnl\_r \ge 0.5 \text{ else } 0$$

### Output (1 Asset)

**`training_labels`:**

| Column                     | Type  | Description                          |
| -------------------------- | ----- | ------------------------------------ |
| All from `features_matrix` | ...   | Inherited columns (features + OHLCV) |
| `label`                    | int64 | 1 (Win), 0 (Loss)                    |
| `pnl_r`                    | float | Profit/loss in R units               |
| `exit_reason`              | str   | tp, sl, time                         |
| `bars_held`                | int   | Bars held until exit                 |
| `entry_price`              | float | Entry price (Open[t+1])              |
| `exit_price`               | float | Exit price at TP/SL/time             |

### File Outputs

- `data/processed/training_labels/run_id={run_id}/data.parquet`

---

## 6. Phase 4: Sampling (Dataset Construction)

### Source File

`app/services/pipeline_executor.py` — `_phase_4_sampling()` method

### Trigger

- **Sequential Execution:** Runs after Phase 3 completes within `DirectPipelineExecutor.run()`
- **Same Thread:** Continues in the background thread

### Input

- `training_labels` (labeled events from Phase 3)

### Configuration (`SamplingConfig`)

```python
class SamplingConfig(Config):
    balance_ratio: float = 1.5          # 1.5 Negatives per Positive
    min_positives: int = 50             # Minimum positive samples required
```

### Dataset Construction Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                     SAMPLING PIPELINE                               │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│   1. SPLIT BY LABEL                                                 │
│   ───────────────                                                   │
│   Positives = label == 1                                            │
│   Negatives = label == 0                                            │
│                                                                     │
│   2. MINIMUM POSITIVE CHECK                                         │
│   ─────────────────────────                                         │
│   Warn if positives < min_positives                                 │
│                                                                     │
│   3. DOWNSAMPLE NEGATIVES                                           │
│   ───────────────────────                                           │
│   target_negatives = positives × balance_ratio                      │
│   Deterministic sample by timestamp hash                             │
│                                                                     │
│   4. FINAL DATASET                                                  │
│   ──────────────                                                    │
│   Combine positives + sampled negatives                             │
│   Sort by timestamp (walk-forward order)                             │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### Output

| Column                       | Type     | Description                      |
| ---------------------------- | -------- | -------------------------------- |
| `timestamp`                  | int64    | Event timestamp                  |
| `datetime`                   | datetime | Human-readable datetime          |
| `RSI_14`                     | float64  | Feature (ML input)               |
| `Funding_Z`                  | float64  | Feature (ML input)               |
| `Z_SMA50`                    | float64  | Feature (ML input)               |
| `Z_SMA200`                   | float64  | Feature (ML input)               |
| `ATR_14`                     | float64  | Feature (ML input)               |
| `ATR_Ratio`                  | float64  | Feature (ML input)               |
| `Vol_Ratio`                  | float64  | Feature (ML input)               |
| `New_50_Low`                 | int64    | Feature (ML input)               |
| `Is_Weekend`                 | int64    | Feature (ML input)               |
| `label`                      | int64    | Target: 1 (Buy) or 0 (Don't Buy) |
| `pnl_r`                      | float64  | Profit/loss in R units           |
| `exit_reason`                | string   | tp, sl, time                     |
| `bars_held`                  | int64    | Bars held until exit             |
| `entry_price`                | float64  | Entry price (Open[t+1])          |
| `exit_price`                 | float64  | Exit price at TP/SL/time         |
| `open/high/low/close/volume` | float64  | OHLCV for backtesting            |

### File Output

- **Path:** `data/processed/training_dataset/run_id={run_id}/data.parquet`

---

## 7. Phase 5: Miner (Rule Extraction)

### Source File

`app/services/pipeline_executor.py` — `_phase_5_miner()` method

### Trigger

- **Sequential Execution:** Runs after Phase 4 completes within `DirectPipelineExecutor.run()`
- **Same Thread:** Continues in the background thread

### Input

- `training_dataset` DataFrame from Phase 4

### Configuration (`MiningConfig`)

```python
class MiningConfig(Config):
    max_depth: int = 2              # Depth 2 = Pairs of conditions (High probability of match)
    min_samples_leaf: int = 30      # Requires significant branch stability
    n_estimators: int = 150         # Diverse forest for consensus
    min_forest_consensus: int = 5   # Require 5 trees to agree (5%) - True Robustness
    n_bins: int = 5                 # Quintiles (Forces structural agreement)
    n_jobs: int = 2                 # Governed by process safety constraints
```

### v6.1.0+ Enhancements

| Feature                     | Logic                                                                                                    | Purpose                                                                                       |
| :-------------------------- | :------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------- |
| **Binned Training**         | Features are quantized into **5 Quintiles** via `KBinsDiscretizer` before training.                      | Forces the forest to find structural "regime" rules rather than overfitting to precise noise. |
| **Deterministic Binning**   | `random_state=42` added to `KBinsDiscretizer` **(v6.4.0)**.                                              | Ensures bin edges are reproducible across runs with the same data. Eliminates random variation in feature discretization. |
| **Logic Simplification**    | Redundant predicates are pruned (e.g., `(RSI > 50) & (RSI > 60)` → `(RSI > 60)`).                        | Fixes consensus fragmentation and improves human interpretability.                            |
| **Canonical Sorting**       | Conditions are sorted alphabetically (Canonical Form) before string hashing.                             | Ensures that `A & B` and `B & A` are counted as the same vote in the consensus engine.        |
| **N_Jobs Safety**           | Parallel execution is capped to prevent scikit-learn process leakage.                                    | Ensures stability in orchestrator environments with limited resources.                        |
| **Signal Deduplication**    | **Two-Stage Filter** (Feature Group grouping + Jaccard < 0.75).                                          | Prunes rules that are structurally redundant or fire on identical data.                       |
| **Strict Holdout Filter**   | **Holdout Precision Check** (Rules must exceed `min_precision` in test set).                             | Eliminates "Lucky Consensus" rules that work in training but fail on invisible data.          |
| **Profitable Rule Filter**  | After per-rule backtest, drops rules with `net_roi_pct <= 0`, keeps top 5 by Sharpe **(v6.4.0)**.        | Eliminates individually unprofitable rules. Prevents portfolios inflated by correlated losers. |

### Rule Extraction, Simplification & Deduplication (v6.3.0)

```python
def deduplicate_rules(rules: list, df: pd.DataFrame, threshold: float):
    """
    1. Feature-Set Uniqueness: Best rule per indicator combination.
    2. Jaccard Similarity: IoU < 0.75 filter.
    Priority: Holdout Precision DESC -> Condition Length ASC.
    """
```

```python
def simplify_conditions(conditions: list) -> list:
    """
    Strictest-Constraint Selection (v6.1.0)
    If Op is '>': Select MAX threshold.
    If Op is '<=': Select MIN threshold.
    """
    # Regex parsing and logic reduction...
    return final_conditions

def extract_rules_translated(tree, feature_names, bin_edges):
    """Extraction → Simplification → Canonical Sorting"""
    # 1. Translate Bin Index -> Real Value
    # 2. Run simplify_conditions()
    # 3. sort() alphabetically
    # 4. Join as "A & B"
```

### Why Random Forest + Rules?

| Model                | Accuracy  | Interpretability | Why Not?                     |
| -------------------- | --------- | ---------------- | ---------------------------- |
| Neural Network       | High      | ❌ Black box     | Can't explain to trader      |
| XGBoost              | Very High | ❌ Boosting      | Same as above                |
| **Random Forest**    | High      | ✅ Rule harvest  | Needs consensus + validation |
| Single Decision Tree | Moderate  | ✅ IF-THEN       | Prone to regime overfit      |

### Feature Exclusion

```python
drop_cols = [
  'timestamp', 'datetime', 'symbol', 'label', 'Label',
  'Pivot_Low', 'Pivot_High',
  'open', 'high', 'low', 'close', 'volume',
  'pnl_r', 'exit_reason', 'bars_held', 'entry_price', 'exit_price',
  'Funding_Z',
  'ATR_14'
]
feature_cols = [c for c in training_dataset.columns if c not in drop_cols]
# Result: RSI_14, Z_SMA50, Z_SMA200, ATR_Ratio, Vol_Ratio, New_50_Low, Is_Weekend
```

### Rule Extraction Algorithm

```python
def extract_tree_rules(tree, feature_names):
  """Extract IF-THEN rules from a single tree leaf nodes."""

  def recurse(node, conditions):
    if is_leaf_node(node):
      train_precision = positives_in_leaf / total_in_leaf

      prediction = 1 if train_precision > 0.5 else 0
      if prediction == 1:
        rules.append({
          "rule_id": f"Node_{node}",
          "condition_human": " AND ".join(conditions),
          "condition_python": " & ".join(conditions),
          "metrics": {"train_precision": train_precision}
        })
    else:
      feature = feature_names[tree.feature[node]]
      threshold = tree.threshold[node]
      recurse(left_child, conditions + [f"{feature} <= {threshold:.4f}"])
      recurse(right_child, conditions + [f"{feature} > {threshold:.4f}"])

  recurse(0, [])
  return rules
```

### Output Schema

```json
{
  "feature_names": [
    "RSI_14",
    "Z_SMA50",
    "Z_SMA200",
    "ATR_Ratio",
    "Vol_Ratio",
    "New_50_Low",
    "Is_Weekend"
  ],
  "global_train_acc": 0.72,
  "global_test_acc": 0.65,
  "rules": [
    {
      "rule_id": "Node_7",
      "condition_human": "RSI_14 <= 28.5 AND Z_SMA200 <= -1.2 AND Vol_Ratio > 1.8",
      "condition_python": "RSI_14 <= 28.5 & Z_SMA200 <= -1.2 & Vol_Ratio > 1.8",
      "metrics": {
        "train_precision": 0.78,
        "train_support": 45,
        "forest_votes": 7,
        "wf_avg_precision": 0.63,
        "wf_min_precision": 0.55,
        "holdout_precision": 0.61,
        "holdout_support": 18
      }
    }
  ],
  "feature_importances": {
    "RSI_14": 0.35,
    "Z_SMA50": 0.22,
    "Vol_Ratio": 0.18
  }
}
```

### Rule Quality Filters

| Metric               | Good Value | Meaning                         |
| -------------------- | ---------- | ------------------------------- |
| Train Precision      | > 0.50     | Majority vote for BUY           |
| **WF Avg Precision** | **> 0.51** | Walk-forward average win rate   |
| Holdout Precision    | > 0.51     | Final unseen holdout win rate   |
| Holdout Support      | > 5        | Statistically meaningful sample |

### File Output

- **Path:** `data/processed/entry_rules/run_id={run_id}/rules.json`

---

## 8. Phase 6: Backtest (Validation)

### Source File

`app/services/pipeline_executor.py` — `_phase_6_backtest()` method

### Trigger

- **Sequential Execution:** Runs after Phase 5 completes within `DirectPipelineExecutor.run()`
- **Same Thread:** Continues in the background thread

### Input

- `entry_rules` (dict/JSON from Phase 5)
- `training_labels` (for feature merger)
- `raw_crypto_ohlcv` (for OHLCV data)

### Configuration (`BacktestConfig`)

```python
class BacktestConfig(Config):
    initial_capital: float = 10000.0
    fee_pct: float = 0.1         # 0.1% per side
    slippage_pct: float = 0.05   # 0.05% slippage
```

### Per-Rule Backtest Execution (v6.4.0)

Phase 6 now performs **individual backtests for each rule** before combining them. This enables:
1. **Per-rule performance metrics** (win rate, Sharpe, ROI per rule)
2. **Profitable Rule Filtering** (drop rules with `net_roi_pct <= 0`)
3. **Top-N Selection** (keep best 5 rules by Sharpe ratio)

```python
# Per-rule backtest loop
for rule in rules:
    rule_signals = features.eval(rule['condition_python'])
    rule_trades = []
    capital = initial_capital
    
    for idx in signal_indices:
        # Same kernel coherence as Oracle
        future_end = future_start + max_bars
        if future_end > len(df):
            continue  # Skip signals without full max_bars window (v6.4.0 coherence)
        
        result = simulate_trade_outcome(
            entry_price=entry_price,
            atr_value=atr,
            future_candles=future_candles,
            sl_mult=self.sl_mult,
            tp_mult=self.tp_mult,
            max_bars=self.max_bars  # Use exact max_bars, not effective_max_bars (v6.4.0)
        )
        
        # Apply friction
        exit_with_slip = result['exit_price'] * (1 - slippage_rate)
        gross_ret = (exit_with_slip - entry_with_slip) / entry_with_slip
        net_ret = gross_ret - 2 * fee_rate
        capital *= (1 + net_ret)
        rule_trades.append({...})
    
    # Calculate per-rule metrics (ROI, Sharpe, etc.)
    per_rule_results.append({...})

# Filter: Keep only profitable rules, top 5 by Sharpe
profitable = [r for r in per_rule_results if r['net_roi_pct'] > 0]
profitable.sort(key=lambda x: x['sharpe'], reverse=True)
filtered_rules = profitable[:5]
```

### Combined Backtest (Summary)

After filtering, remaining rule trades are aggregated chronologically with position blocking:

```python
# Combine trades from all filtered rules
all_trades = []
for rule_result in filtered_rules:
    all_trades.extend(rule_result['trades_list'])

all_trades.sort(key=lambda t: t['signal_timestamp'])

# Sequential execution with position blocking
combined_capital = initial_capital
for trade in all_trades:
    if trade['signal_timestamp'] > current_position_exit:
        combined_capital *= (1 + trade['net_return_pct'] / 100)
        combined_trades.append(trade)
        current_position_exit = trade['exit_date']
```

### Trade Results

Each trade returns:

| Field            | Type     | Description                       |
| ---------------- | -------- | --------------------------------- |
| `result`         | string   | "TP", "SL", "TRAIL_SL", or "TIME" |
| `entry_date`     | datetime | Entry timestamp                   |
| `exit_date`      | datetime | Exit timestamp                    |
| `entry_price`    | float64  | Entry price (with slippage)       |
| `exit_price`     | float64  | Exit price (with slippage)        |
| `bars_held`      | int64    | Duration in bars                  |
| `return_pct_net` | float64  | Net return after fees             |
| `rule_id`        | string   | Which rule triggered this trade   |

### Output Metrics

```json
{
  "trades": 45,
  "win_rate": 57.8,
  "return_pct": 23.5,
  "rules_evaluated": 12,
  "rule_attribution": { "RF_00": 18, "RF_01": 9 },
  "miner_meta": { "holdout_period": "2023-01-01 to 2024-01-01" }
}
```

### File Outputs

- `data/processed/backtest_results/run_id={run_id}/trades.parquet`
- `data/processed/backtest_results/run_id={run_id}/metrics.json`

---

---

## 9. Phase 7: Reporting (Atomic Deployment)

### Source File

`app/services/pipeline_executor.py` — `_phase_7_reporting()` method

### Purpose

Phase 7 is the "Quality Control" layer. It aggregates data from all previous phases, generates a comprehensive performance report, and **atomically deploys** the results to the project root **only after a successful pipeline run**.

### Trigger

- **Final Phase:** Runs after Phase 6 completes within `DirectPipelineExecutor.run()`
- **Success Only:** Root file deployment (atomic copy) only occurs if all phases succeed
- **Same Thread:** Continues in the background thread

### Atomic Deployment Architecture

OpenFlux uses an "Isolated-First, Success-Second" deployment strategy to prevent race conditions and ensure data integrity.

1.  **Isolated Storage**: All outputs (JSON, Parquet) are first saved to run-specific directories: `data/processed/reports/run_id={run_id}/`.
2.  **Success Validation**: Phase 7 verifies that required metrics exist and Phase 6 completed successfully.
3.  **Atomic Promotion**: Only upon Phase 7 completion, `final_report.json` and `entry_rules.json` are atomically copied to the project root.

### Key Logic: 1970 Date Fix

The reporting layer enforces millisecond precision to prevent grouping errors:

```python
# Fixed in v6.1.0: Enforce unit='ms'
df['Year'] = pd.to_datetime(df['Exit_Date'], unit='ms').dt.year
```

### Output Schema (`final_report.json`)

| Field                | Description                                             |
| :------------------- | :------------------------------------------------------ |
| `summary`            | High-level metrics (Profit Factor, Win Rate, Drawdown). |
| `yearly_performance` | Returns grouped by calendar year (e.g., "2024": 0.45).  |
| `best_rules`         | The top 5 rules by holdout precision from the Miner.    |
| `backtest_metrics`   | Raw internal metrics from Phase 6.                      |

---

## 10. Shared Logic Kernel

### Source File

`app/services/pipeline_executor.py` — Function: `simulate_trade_outcome()`

### Purpose

**Guarantees Coherence:** The exact same function is used for:

1. **Oracle labeling** (Phase 3) — Vectorized numpy implementation for speed
2. **Backtest validation** (Phase 6) — Per-rule trade simulation

This eliminates mismatch between training metrics (Oracle precision) and backtest metrics (realized win rate).

### Constants (Tunable Risk Parameters)

```python
SL_MULT = 1.5       # Stop Loss = Entry - (ATR × 1.5)
TP_MULT = 4.0       # Take Profit = Entry + (ATR × 4.0)
MAX_BARS = 72       # Maximum holding period before Time Stop
```

### Algorithm

```python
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
    
    Returns:
        outcome: 1 (win) or 0 (loss)
        pnl_r: Profit/loss in R-multiples
        exit_reason: 'tp', 'sl', or 'time'
        bars_held: Duration
        exit_price: Exit price
    """
    if pd.isna(atr_value) or atr_value <= 0:
        return {"outcome": 0, "pnl_r": 0.0, "exit_reason": "invalid_atr",
                "bars_held": 0, "exit_price": entry_price}
    
    stop_loss = entry_price - (atr_value * sl_mult)
    take_profit = entry_price + (atr_value * tp_mult)
    risk = entry_price - stop_loss
    
    candles = future_candles.head(max_bars)
    for pos, (_, candle) in enumerate(candles.iterrows()):
        # Check SL first (conservative intrabar assumption)
        if candle["low"] <= stop_loss:
            pnl_r = (stop_loss - entry_price) / risk if risk > 0 else -1.0
            return {"outcome": 0, "pnl_r": round(pnl_r, 3), "exit_reason": "sl",
                    "bars_held": pos + 1, "exit_price": stop_loss}
        
        # Check TP
        if candle["high"] >= take_profit:
            # v6.4.0 FIX: Correct R-multiple calculation
            pnl_r = round(tp_mult / sl_mult, 3) if sl_mult > 0 else tp_mult
            return {"outcome": 1, "pnl_r": pnl_r, "exit_reason": "tp",
                    "bars_held": pos + 1, "exit_price": take_profit}
    
    # Time stop: Exit at close of last bar
    exit_price = candles.iloc[-1]["close"]
    pnl_r = (exit_price - entry_price) / risk if risk > 0 else 0.0
    outcome = 1 if pnl_r >= 0.5 else 0  # Label as win if >= 0.5R profit
    return {"outcome": outcome, "pnl_r": round(pnl_r, 3), "exit_reason": "time",
            "bars_held": len(candles), "exit_price": exit_price}
```

### v6.4.0 Critical Fix: `pnl_r` Calculation

**Previous versions (v6.3.0 and earlier):**
```python
# INCORRECT for TP exits when sl_mult ≠ 1.0
if candle["high"] >= take_profit:
    return {"outcome": 1, "pnl_r": tp_mult, ...}  # Raw TP_MULT
```

**v6.4.0 fix:**
```python
# CORRECT: True R-multiple accounting
if candle["high"] >= take_profit:
    pnl_r = round(tp_mult / sl_mult, 3) if sl_mult > 0 else tp_mult
    return {"outcome": 1, "pnl_r": pnl_r, ...}
```

**Impact:**
- `SL=1.0, TP=3.0`: Both versions return `3.0R` ✅ (no change)
- `SL=1.5, TP=4.0`: v6.3.0 returned `4.0R` ❌, v6.4.0 returns `2.67R` ✅
- `SL=2.0, TP=5.0`: v6.3.0 returned `5.0R` ❌, v6.4.0 returns `2.5R` ✅

This affected `holdout_avg_r` (rule ranking metric) and per-rule backtest `avg_r`. Capital ROI calculations were unaffected (they use real prices), but rule selection was biased toward inflated R-multiple metrics.

### Coherence Enforcement (v6.4.0)

**Oracle and Backtest now use identical windowing:**

```python
# ORACLE (Phase 3)
future_end = future_start + self.max_bars
if future_end > len(ts_index):
    continue  # Skip this bar — insufficient future data

# BACKTEST (Phase 6)
future_end = future_start + self.max_bars
if future_end > len(df):
    continue  # Skip this signal — insufficient future data

# Both call kernel with exact max_bars
result = simulate_trade_outcome(
    ...,
    max_bars=self.max_bars  # NOT effective_max_bars
)
```

**Previous versions (v6.3.0):**
- Oracle: Strictly required `max_bars` future data
- Backtest: Used `effective_max_bars = min(max_bars, available_data)`
- **Result:** Backtest traded signals near data end that Oracle never labeled → coherence violation

**v6.4.0:**
- Both phases skip signals without exactly `max_bars` future candles
- Guarantees Oracle and Backtest evaluate identical signal sets

---

## 11. Frontend Integration & REST API Flow

### Overview

The research-terminal frontend (React/TypeScript) runs in a **browser sandbox** — an isolated runtime with no direct access to backend file systems. All communication is via REST API polling. This architecture ensures security and enables stateless, horizontally-scalable backend deployments.

### Frontend Architecture (research-terminal/)

```
research-terminal/
├── src/
│   ├── components/
│   │   ├── KernelPanel.tsx        ← Config input (manually set)
│   │   ├── ChatPanel.tsx           ← Message sending
│   │   ├── Header.tsx              ← Nav
│   │   ├── SettingsModal.tsx       ← Global settings
│   │   └── Dashboard.tsx           ← Results display
│   ├── hooks/
│   │   ├── useConfigStore.ts       ← Zustand state (config)
│   │   ├── useExperimentStore.ts   ← Zustand state (runs)
│   │   └── use-mobile.tsx
│   ├── lib/
│   │   └── api.ts                  ← HTTP client (fetch)
│   └── pages/
│       ├── Index.tsx               ← Main page
│       └── NotFound.tsx
```

### Key Frontend Constants (Hard-Coded Defaults)

These are set in `research-terminal/src/components/KernelPanel.tsx` and sent with every pipeline request:

```typescript
const DEFAULT_CONFIG = {
  sl_mult: 1.5,           // Stop Loss multiplier
  tp_mult: 4.0,           // Take Profit multiplier
  max_bars: 72,           // Max duration before Time Stop
  capital: 10000,         // Initial capital for backtest
  fee_pct: 0.05,          // Taker fee percentage
  slippage_pct: 0.05,     // Slippage percentage
  similarity_threshold: 0.75  // Jaccard threshold for dedup
};
```

### Complete Frontend→Backend Request Flow

#### 1. User Configures Strategy (Manual)

```typescript
// User sets config in KernelPanel
const config = {
  symbol: "BTC/USDT",
  timeframe: "4h",
  exchange_id: "binance",
  days_back: 365,
  sl_mult: 1.5,
  tp_mult: 4.0,
  // ... etc
};

useConfigStore.setState({ currentConfig: config });
```

#### 2. User Sends Chat Message

```typescript
// KernelPanel.tsx
const handleSend = async () => {
  const message = "Mine BTC 4h";
  
  // POST to backend
  const response = await fetch(`/api/chats/${chatId}/message`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      text: message,
      custom_config: currentConfig  // From Zustand store
    })
  });
  
  const result = await response.json();
  // result.strategy_id = 1
  // result.run_id = "a1b2c3d4"
  // result.status = "RUNNING"
};
```

#### 3. Backend Receives, Parses, Spawns Thread

```python
# app/routers/chats.py
@router.post("/api/chats/{chat_id}/message")
async def send_message(chat_id: int, req: MessageRequest):
    # 1. Parse with LLM
    intent = parse_user_intent(req.text, history, req.custom_config)
    
    # 2. Create Strategy record
    strategy = Strategy(
        id=None,  # Auto-increment
        run_id="a1b2c3d4",  # uuid4()[:8]
        status="RUNNING",
        config_json=req.custom_config,
        created_at=now
    )
    db.add(strategy); db.commit()
    
    # 3. Spawn background thread
    thread = threading.Thread(
        target=_run_pipeline_background,
        args=(strategy.id, req.custom_config)
    )
    thread.start()
    
    # 4. Return immediately with strategy_id
    return {
        "strategy_id": strategy.id,
        "run_id": strategy.run_id,
        "status": "RUNNING"
    }
```

#### 4. Frontend Polls Status (Polling Loop)

```typescript
// research-terminal/src/lib/api.ts
const pollStatus = async (strategyId: number) => {
  let isComplete = false;
  
  while (!isComplete) {
    const response = await fetch(`/api/strategies/${strategyId}/status`);
    const { status, progress, current_step, elapsed_time } = await response.json();
    
    // Update UI
    console.log(`${current_step} ... ${progress}%  (${elapsed_time}s)`);
    
    // Check if done
    if (status === "COMPLETED" || status === "FAILED") {
      isComplete = true;
    } else {
      // Wait 1 second before polling again
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  }
};
```

**Backend Status Response Example:**

```json
{
  "strategy_id": 1,
  "run_id": "a1b2c3d4",
  "status": "RUNNING",
  "progress": 45,
  "current_step": "Backtesting",
  "elapsed_time": 125,
  "phase_times": {
    "phase_1": 10,
    "phase_2": 15,
    "phase_3": 25,
    "phase_4": 5,
    "phase_5": 40,
    "phase_6": 30
  }
}
```

#### 5. Pipeline Executes (Background Thread)

```python
# app/routers/chats.py
def _run_pipeline_background(strategy_id: int, config: dict):
    # Get fresh DB session
    with SessionLocal() as db:
        strategy = db.query(Strategy).filter_by(id=strategy_id).first()
        
        # Execute all 7 phases
        executor = DirectPipelineExecutor(config=config, run_id=strategy.run_id)
        result = executor.run()  # Phases 1→7 run sequentially
        
        # Update strategy record
        if result.status == "COMPLETED":
            strategy.status = "COMPLETED"
            strategy.result_path = f"data/processed/reports/{strategy.run_id}/final_report.json"
            
            # ATOMIC DEPLOYMENT: Copy root files only on success
            shutil.copy(
                f"data/processed/reports/{strategy.run_id}/final_report.json",
                "./final_report.json"
            )
            shutil.copy(
                f"data/processed/entry_rules/{strategy.run_id}/rules.json",
                "./entry_rules.json"
            )
        else:
            strategy.status = "FAILED"
            strategy.error_message = result.error
        
        db.commit()
```

#### 6. Frontend Fetches Results (when status == "COMPLETED")

```typescript
// Once polling returns COMPLETED, fetch full results
const results = await fetch(`/api/strategies/${strategyId}/results`).then(r => r.json());

// Response contains:
// {
//   rules: [{condition: "RSI > 50 & ATR_Ratio < 0.05", ..., precision: 0.62}],
//   backtest_metrics: {total_trades: 15, win_rate: 0.60, avg_r: 1.8, sharpe: 1.23},
//   holdout_score: 0.58,
//   capital_curve: [...],
//   trades: [{entry: 100, exit: 105, pnl_r: 0.5, ...}]
// }

// Fetch visualizations
const candleChart = await fetch(`/api/strategies/{strategyId}/viz/candles`).then(r => r.blob());
const equityChart = await fetch(`/api/strategies/{strategyId}/viz/equity`).then(r => r.blob());

// Render in dashboard
renderRules(results.rules);
renderEquityCurve(results.capital_curve);
renderTrades(results.trades);
```

### "Sandbox" Security Model

**Frontend in Browser Sandbox:**
- ✅ Cannot access filesystem
- ✅ Cannot execute arbitrary commands
- ✅ Cannot read environment variables
- ✅ Cannot directly connect to database
- ✅ All I/O via REST API only

**Backend Trusted Zone:**
- ✅ Direct file access (data/processed/)
- ✅ Database access
- ✅ Pipeline execution
- ✅ Result aggregation

**Trust Boundary:**
```
┌───────────────────────────────────────────────────────┐
│  BROWSER (Sandbox)                                    │
│  ├─ React Components                                 │
│  ├─ State (Zustand)                                  │
│  ├─ HTTP Client (fetch)                              │
│  └─ NO LOCAL FILE ACCESS                             │
└──────────────────┬──────────────────────────────────┘
                   │ HTTP + JSON
                   │ (REST API)
                   ▼
┌───────────────────────────────────────────────────────┐
│  BACKEND (Trusted Zone)                               │
│  ├─ FastAPI Server                                   │
│  ├─ DirectPipelineExecutor                           │
│  ├─ Database (SQLModel)                              │
│  ├─ File I/O (data/processed/)                        │
│  └─ Root Atomicdeploy (final_report.json)            │
└───────────────────────────────────────────────────────┘
```

---

## 10. API Reference

### Base URL

`http://localhost:8000`

> **Note:** All API endpoints (except health check) use the `/api` prefix.

### Authentication

Authentication is planned but not enforced in the current backend. Clerk JWT support will be added later.

---

### 10.1 Health Check

```http
GET /
```

**Response:**

```json
{
  "status": "online",
  "system": "OpenFlux Hybrid Engine"
}
```

---

### 10.2 Chat Management

#### Create Chat Session

```http
POST /api/chats/?title={title}
```

| Parameter | Type   | Location | Required | Default    |
| --------- | ------ | -------- | -------- | ---------- |
| `title`   | string | query    | No       | "New Chat" |

**Response:**

```json
{
  "id": 1,
  "user_id": 1,
  "title": "BTC Mining Strategy",
  "created_at": "2026-02-04T12:00:00Z"
}
```

---

#### List Chat Sessions

```http
GET /api/chats/
```

**Response:** Array of chat objects ordered by newest first.

---

#### Get Chat History

```http
GET /api/chats/{chat_id}
```

**Response:**

```json
{
  "id": 1,
  "title": "BTC Mining Strategy",
  "created_at": "2026-02-04T12:00:00Z",
  "messages": [
    {
      "id": 1,
      "chat_id": 1,
      "role": "user",
      "content": "Mine BTC on 4h",
      "config_json": null,
      "created_at": "2026-02-04T12:01:00Z"
    },
    {
      "id": 2,
      "chat_id": 1,
      "role": "assistant",
      "content": "Starting mining job...",
      "config_json": "{...}",
      "created_at": "2026-02-04T12:01:05Z"
    }
  ]
}
```

---

### 10.3 Messaging (Pipeline Trigger)

```http
POST /api/chats/{chat_id}/message?text={message}
```

| Parameter | Type   | Location | Required | Description       |
| --------- | ------ | -------- | -------- | ----------------- |
| `chat_id` | int    | path     | Yes      | Chat session ID   |
| `text`    | string | query    | Yes      | User message text |

**Response — Pipeline Started:**

```json
{
  "message_id": 42,
  "role": "assistant",
  "content": "✅ **Mining Started!**\nRun ID: `a1b2c3d4`\nSymbol: `BTC/USDT`\n\nView progress at: http://localhost:3001",
  "strategy_id": 1,
  "action": "RUN_STRATEGY"
}
```

**Action Types:**

| Action         | Description                     |
| -------------- | ------------------------------- |
| `RUN_STRATEGY` | Pipeline triggered successfully |
| `CLARIFY`      | LLM needs more information      |
| `NONE`         | General conversation, no action |

---

### 10.4 Strategy Details

```http
GET /api/strategies/{id}
```

**Response:**

```json
{
  "id": 1,
  "name": "BTC/USDT 4h Mining",
  "symbol": "BTC/USDT",
  "timeframe": "4h",
  "status": "COMPLETED",
  "user_id": 1,
  "chat_id": 1,
  "pipeline_run_id": "4f3d7bf0-1fb4-478b-af08-eb4309a1461e",
  "created_at": "2026-01-31T10:30:00Z",
  "completed_at": "2026-01-31T10:35:42Z",
  "metrics_json": null,
  "config": {
    "ops": {
      "raw_crypto_ohlcv": {
        "config": {
          "symbol": "BTC/USDT",
          "timeframe": "4h",
          "exchange_id": "binance"
        }
      }
    }
  }
}
```

**Status Values:**

| Status      | Description                       |
| ----------- | --------------------------------- |
| `PENDING`   | Created, pipeline not yet started |
| `RUNNING`   | Pipeline is executing             |
| `COMPLETED` | Finished successfully             |
| `FAILED`    | Pipeline encountered an error     |
| `STARTED`   | Pipeline started (treated as running) |

---

### 10.5 Mining Results

```http
GET /api/strategies/{id}/results
```

**Note:** Returns `409` if the pipeline has not completed.

**Response:**

```json
{
  "summary": {
    "total_trades": 195,
    "win_rate": 0.5846,
    "avg_trade_return": 0.0125,
    "net_profit": 4125.67,
    "final_capital": 14125.67,
    "profit_factor": 2.25,
    "max_drawdown": -0.08
  },
  "yearly_performance": {
    "2024": 0.45,
    "2025": 0.12
  },
  "baselines": {
    "strategy": {
      "avg_return": 0.209,
      "win_rate": 0.385
    },
    "random_baseline": {
      "avg_return": 0.019,
      "win_rate": 0.335
    },
    "edge": {
      "vs_random": 0.19
    }
  },
  "rules": [
    {
      "rule_id": "Node_6",
      "condition_human": "RSI_14 <= 28.5 AND Vol_Ratio > 1.8",
      "condition_python": "RSI_14 <= 28.5 & Vol_Ratio > 1.8",
      "metrics": {
        "train_precision": 0.913,
        "wf_avg_precision": 0.612,
        "holdout_precision": 0.684,
        "forest_votes": 9
      }
    }
  ],
  "feature_importances": {
    "RSI_14": 0.336,
    "Vol_Ratio": 0.664
  },
  "rules_meta": {
    "strategy": "RandomForest_WalkForward_Temporal",
    "holdout_period": "2023-01-01 to 2024-01-01"
  },
  "best_rules": [
    {
      "rule_id": "RF_00",
      "condition_human": "RSI_14 <= 28.5 AND Vol_Ratio > 1.8"
    }
  ]
}
```

**Metric Definitions:**

| Metric           | Description                                        |
| ---------------- | -------------------------------------------------- |
| `win_rate`       | Percentage of profitable trades (0.0 - 1.0)        |
| `profit_factor`  | Gross profit / Gross loss (>1.0 is profitable)     |
| `max_drawdown`   | Largest peak-to-trough decline (negative value)    |
| `overfit_ratio`  | Train precision / Test precision (<1.5 is healthy) |
| `edge.vs_random` | Strategy avg return - Random baseline avg return   |

---

### 10.6 Visualization Endpoints

#### Combined Visualization (Recommended)

```http
GET /api/strategies/{id}/viz/all
```

Returns all visualization data in one request for efficient loading.

**Response:**

```json
{
  "candles": [
    {
      "time": 1609459200,
      "open": 28923.63,
      "high": 29600.0,
      "low": 28690.17,
      "close": 29331.69,
      "volume": 12500.5
    }
  ],
  "zigzag": [],
  "trades": [
    {
      "time": 1615766400,
      "position": "belowBar",
      "color": "#2196F3",
      "shape": "arrowUp",
      "text": "BUY"
    }
  ],
  "equity": [{ "time": 1609459200, "value": 10000.0 }]
}
```

> **Note:** `time` is Unix timestamp in **seconds** (TradingView format).
> **Note:** `zigzag` may be empty on unbiased-kernel runs (legacy only).

---

#### Candles Only

```http
GET /api/strategies/{id}/viz/candles
```

**Response:**

```json
{
  "symbol": "BTC/USDT",
  "timeframe": "4h",
  "candles": [
    {
      "time": 1609459200,
      "open": 28923.63,
      "high": 29600.0,
      "low": 28690.17,
      "close": 29331.69
    }
  ]
}
```

---

#### ZigZag Pivots (Legacy/Optional)

```http
GET /api/strategies/{id}/viz/zigzag
```

> **Note:** Only available if a legacy `zigzag_pivots` artifact exists for the run.

**Response:**

```json
{
  "deviation_pct": 8.0,
  "pivots": [{ "time": 1609459200, "price": 28690.17, "type": "LOW" }]
}
```

**Pivot Types:**

| Type   | Description                    | Chart Marker      |
| ------ | ------------------------------ | ----------------- |
| `LOW`  | Local minimum (buy candidate)  | Green triangle up |
| `HIGH` | Local maximum (sell candidate) | Red triangle down |

---

#### Trade Markers

```http
GET /api/strategies/{id}/viz/trades?rule_id={rule_id}
```

| Parameter | Type   | Location | Required | Description             |
| --------- | ------ | -------- | -------- | ----------------------- |
| `rule_id` | string | query    | No       | Filter by specific rule |

**Response:**

```json
{
  "total_trades": 195,
  "trades": [
    {
      "trade_id": 1,
      "rule_id": "Node_6",
      "entry_time": 1615766400,
      "entry_price": 55800.0,
      "exit_time": 1616371200,
      "exit_price": 58500.0,
      "return_pct": 4.84,
      "duration_bars": 42,
      "exit_reason": "TP"
    }
  ]
}
```

**Exit Reasons:**

| Reason | Description                | Color  |
| ------ | -------------------------- | ------ |
| `TP`   | Take Profit hit            | Green  |
| `SL`   | Stop Loss hit              | Red    |
| `TIME` | Max holding period reached | Orange |

---

#### Equity Curve

```http
GET /api/strategies/{id}/viz/equity
```

**Response:**

```json
{
  "initial_capital": 10000.0,
  "final_capital": 14125.67,
  "max_equity": 15200.0,
  "min_equity": 9800.0,
  "max_drawdown_pct": -8.0,
  "curve": [{ "time": 1609459200, "equity": 10000.0, "drawdown_pct": 0.0 }]
}
```

---

### 10.7 Pipeline Status

```http
GET /api/strategies/{id}/status
```

**Response:**

```json
{
  "strategy_id": 1,
  "pipeline_run_id": "4f3d7bf0",
  "status": "RUNNING",
  "current_step": "backtest_results",
  "steps": [
    { "name": "raw_crypto_ohlcv", "status": "COMPLETED" },
    { "name": "features_matrix", "status": "COMPLETED" },
    { "name": "training_labels", "status": "COMPLETED" },
    { "name": "training_dataset", "status": "COMPLETED" },
    { "name": "entry_rules", "status": "COMPLETED" },
    { "name": "backtest_results", "status": "RUNNING" }
  ],
  "progress": 85,
  "started_at": "2026-01-31T10:30:00Z",
  "elapsed_seconds": 120
}
```

**Step Status Values:**

| Status      | Description                     |
| ----------- | ------------------------------- |
| `PENDING`   | Not yet started                 |
| `RUNNING`   | Currently executing             |
| `COMPLETED` | Finished successfully           |
| `FAILED`    | Error occurred                  |
| `SKIPPED`   | Skipped due to upstream failure |

---

### 10.8 Error Responses

All endpoints return errors in this format:

**404 Not Found:**

```json
{
  "detail": "Strategy not found"
}
```

**500 Internal Server Error:**

```json
{
  "detail": "Failed to read parquet file: FileNotFoundError"
}
```

---

## 11. File System Outputs

### Directory Structure

```
data/
├── raw/
│   └── crypto/
│       ├── binance_BTC-USDT_1h.parquet        # Cached OHLCV
│       └── funding/
│           └── binance_BTC-USDT_funding.parquet
│
└── processed/
    ├── features_matrix/
    │   └── run_id={run_id}/
    │       └── data.parquet
    │
    ├── training_labels/
    │   └── run_id={run_id}/
    │       └── data.parquet
    │
    ├── training_dataset/
    │   └── run_id={run_id}/
    │       └── data.parquet
    │
    ├── entry_rules/
    │   └── run_id={run_id}/
    │       └── rules.json
    │
    ├── backtest_results/
    │   └── run_id={run_id}/
    │       ├── trades.parquet
    │       └── metrics.json
    │
    └── reports/
        └── run_id={run_id}/
            ├── final_report.json
            └── entry_rules.json

# PROJECT ROOT (Atomic Deployment)
├── final_report.json                 # Copied from the latest successful run
└── entry_rules.json                  # Copied from the latest successful run
```

### File Formats

| Asset              | Format  | Size (typical) |
| ------------------ | ------- | -------------- |
| `raw_crypto_ohlcv` | Parquet | 5-50 MB        |
| `features_matrix`  | Parquet | 2-20 MB        |
| `training_labels`  | Parquet | 100 KB - 2 MB  |
| `training_dataset` | Parquet | 50 KB - 1 MB   |
| `entry_rules`      | JSON    | 5-50 KB        |
| `backtest_results` | Parquet | 10-100 KB      |

---

## 12. Configuration Reference

### Complete Pipeline Configuration (`pipeline_config.yaml`)

The pipeline uses a **Resource-Agnostic YAML Configuration** model. Values in YAML override code defaults and are bound to the Dagster Asset Graph.

| Section      | Parameter              | v6.1.0 Default | Description                      |
| :----------- | :--------------------- | :------------- | :------------------------------- |
| **Global**   | `symbol`               | "BTC/USDT"     | Single source of truth for pair. |
|              | `timeframe`            | "1h"           | Shared timeframe across all ops. |
|              | `sl_mult`              | 1.5            | Stop loss distance.              |
|              | `tp_mult`              | 4.0            | Take profit distance.            |
|              | `max_bars`             | 72             | Time stop duration.              |
| **Miner**    | `max_depth`            | 2              | Depth of decision trees.         |
|              | `min_samples_leaf`     | 30             | Min samples per leaf.            |
|              | `n_bins`               | 5              | Quantile binning resolution.     |
|              | `min_forest_consensus` | 5              | Trees required for agreement.    |
|              | `similarity_threshold` | 0.85           | Jaccard overlap max (v6.2.0).    |
|              | `n_jobs`               | 2              | Process limit (stability).       |
| **Backtest** | `initial_capital`      | 10000.0        | Starting balance.                |
|              | `fee_pct`              | 0.1            | Market order fee (%).            |
|              | `slippage_pct`         | 0.05           | Expected execution slide (%).    |

---

## Appendix: Quick Reference

### Data Flow Summary

```
User Message → LLM Parse → Dagster Trigger
    ↓
Phase 1: CCXT → OHLCV + Funding Rates
    ↓
Phase 2: Features (RSI, ATR, Z-Scores, etc.)
    ↓
Phase 3: Kernel Simulation → Labels (1, 0)
    ↓
Phase 4: Downsample Negatives → Balanced Dataset
    ↓
Phase 5: Random Forest → IF-THEN Rules
    ↓
Phase 6: ProductionBacktester → Trade Results
    ↓
Phase 7: Success → Root Deployment (Atomic)
    ↓
API Response → Frontend Dashboard
```

### Important Equations

| Concept              | Formula                                                |
| -------------------- | ------------------------------------------------------ |
| Z-Score              | $Z = \frac{Value - Mean}{StdDev}$                      |
| Stop Loss            | $SL = Entry - (ATR \times 1.5)$                        |
| Take Profit          | $TP = Entry + (ATR \times 5.0)$                        |
| Trailing Stop Floor  | $Floor = Entry + (ATR \times 2.0)$ (Fixed in Kernel)   |
| Relative Take Profit | $TP = ATR_{signal} \times TP\_MULT$ (Coherent Scaling) |
| Net PnL              | $PnL_{net} = PnL_{gross} - 2 \times Fee$               |

---

---

## Changelog Summary+


### v6.4.0 (February 24, 2026) — Correctness & Coherence

**Critical Bug Fixes:**
1. **Funding Rate Cache Corruption** — OHLCV cache now saved before funding rate merge. Prevents duplicate `fundingRate_x`/`fundingRate_y` columns on re-runs.
2. **`pnl_r` Calculation** — TP exits now return correct R-multiple: `tp_mult / sl_mult` instead of raw `tp_mult`. Fixes inflated metrics when `sl_mult ≠ 1.0`.
3. **Oracle/Backtest `max_bars` Coherence** — Both phases now require exactly `max_bars` future data. Eliminates trades on signals Oracle never labeled.
4. **Deterministic Binning** — Added `random_state=42` to `KBinsDiscretizer` for reproducible quantile bin edges.
5. **Profitable Rule Filtering** — Per-rule backtest now drops rules with `net_roi_pct <= 0`, keeps top 5 by Sharpe ratio.

**Impact:** Eliminates 4 correctness bugs and 1 strategic flaw. Rules are now selected based on accurate metrics and individual profitability.

### v6.3.0 (February 8, 2026) — Strict Holdout Filter & Quality Priority

- Strict holdout validation (rules must exceed `min_precision` on test set)
- Quality-first deduplication (sort by holdout precision desc → condition length asc)

### v6.2.1 (January 25, 2026) — Two-Stage Deduplication

- Stage 1: Feature-set uniqueness (best rule per indicator combo)
- Stage 2: Jaccard < 0.75 similarity filter

### v6.2.0 (January 18, 2026) — Signal Deduplication

- Jaccard similarity-based signal overlap detection

### v6.1.0 (January 5, 2026) — Binned Mining & Logic Simplification

- Quintile binning for structural regime rules
- Redundant predicate pruning
- Canonical sorting for consensus

### v4.0.0 (December 2025) — Unbiased Oracle

- Removed ZigZag pre-selection
- Oracle labels EVERY bar

---

_Document generated by OpenFlux Team — February 24, 2026_
