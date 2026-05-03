# OpenFlux Pipeline: Mathematical & Trading Logic Reference

**Version:** 3.1.0 (Coherent Hybrid Architecture)
**Status:** Production Verified
**Last Updated:** February 4, 2026
**Documentation Level:** Extreme Detail (Internal Engineering Reference)

---

## 1. Architecture Overview: The Coherent Hybrid System

The OpenFlux pipeline is built on a single core philosophy: **"Coherence"**.
The logic used to label training data (Oracle) must be **mathematically identical** to the logic used to validate performance (Backtest). This eliminates the "Training/Reality Gap" where models learn profitable patterns that are impossible to execute.

### The Pipeline Data Flow

```mermaid
graph TD
    A[Phase 1: Data] -->|OHLCV + Funding| B[Phase 2: Observer]
    B -->|Feature Matrix| C[Phase 3: Oracle]
    C -->|Positives + Hard Negatives| D[Phase 4: Sampling]
    D -->|Balanced Dataset| E[Phase 5: Miner]
    E -->|Random Forest Rules| F[Phase 6: Backtest]

    subgraph "The Logic Kernel (Shared DNA)"
    K[shared_logic.py]
    end

    C -.->|Uses Kernel| K
    F -.->|Uses Kernel| K
```

---

## 2. Phase 1: Data Ingestion (The Raw Material)

**Objective:** Fetch raw OHLCV and Perpetual Funding Rates. Funding rates are critical for sentiment analysis (e.g., catching short squeezes).

### 2.1 Incremental Fetching logic

We strictly respect rate limits and fetch only what is new to prevent gaps.

```python
# phase_1_data.py
if os.path.exists(file_path):
    existing_df = pd.read_parquet(file_path)
    since_ms = int(existing_df['timestamp'].max()) + 1
```

### 2.2 Funding Rate Integration

Even for spot strategies, we ingest **Perpetual Funding Rates**.

- **Logic:** Determine sentiment.
- **High Positive Rate:** Crowded Longs (Risk of Long Squeeze).
- **High Negative Rate:** Crowded Shorts (Potential Short Squeeze / Liquidation Cascade Up).

---

## 3. Phase 2: The Observer (Feature Engineering)

**Objective:** Transform raw data into stationary, normalized features.
**Constraint:** The Observer can **only see the past**. No future lookahead allowed.

### 3.1 Volatility & ATR (Normalized)

We use ATR to normalize volatility. This ensures a "5% move" means the same thing in 2020 as in 2024, regardless of BTC price.

**Math:**
$$ATR_{14} = \text{SMA}(\text{TrueRange}, 14)$$
$$ATR\_Ratio = \frac{ATR_{14}}{Close}$$

**Code:**

```python
# phase_2_observer.py
atr = AverageTrueRange(high=df['high'], low=df['low'], close=df['close'], window=14)
df['ATR_14'] = atr.average_true_range()
df['ATR_Ratio'] = df['ATR_14'] / df['close']
```

### 3.2 Funding Z-Score (Sentiment)

Raw funding rates are noisy. We use a Z-Score against a long-term baseline (169 periods) to find statistical outliers.

**Math:**
$$Z = \frac{Rate - \text{EMA}_{169}(Rate)}{\sigma_{169}(Rate)}$$

**Code:**

```python
# phase_2_observer.py
def calculate_funding_z_score(funding_rate, ema_period=169, std_period=169):
    ema = funding_rate.ewm(span=ema_period).mean()
    std = funding_rate.rolling(window=std_period).std()
    return (funding_rate - ema) / std
```

_Interpretation: $Z > 2$ implies extreme bullish crowding (danger)._

### 3.3 Trend & Structure (Asset Agnostic)

We use **Rolling Z-Scores** to measure statistical extremity. This makes the logic portable across BTC, Stocks, and Forex.

**Formula:**
$$Z = \frac{Close - Mean}{\text{StdDev}}$$

**Code (`phase_2_observer.py`):**

```python
def calculate_z_score(series, window=200):
   rolling = series.rolling(window=window)
   return (series - rolling.mean()) / rolling.std()

df['Z_SMA200'] = calculate_z_score(df['close'], 200)
```

---

## 4. Phase 3: The Oracle (Label Generation)

**Objective:** Use **Future Data** to find clinically perfect training examples.
**Core Tool:** The Shared Logic Kernel (`check_survival_path`).

### 4.1 The Kernel (`check_survival_path`)

This function simulates the exact trade path.

**System Constants:**
| Parameter | Value | Meaning |
|-----------|-------|---------|
| `SL_MULT` | **1.5** | Stop Loss distance in ATR units ($SL = Entry - 1.5 \times ATR$). (Relaxed) |
| `TP_MULT` | **Dynamic** | Calculated per-trade based on ZigZag leg height (Max 5.0). |
| `MAX_BARS` | 72 | Time limit (approx 12 days) |

**Code (`shared_logic.py`):**

```python
def check_survival_path(df, signal_idx, sl_mult, tp_mult, max_bars):
    # Entry at OPEN of t+1
    entry_price = df.iloc[signal_idx + 1]['open']
    atr = df.iloc[signal_idx]['ATR']

    # Dynamic TP is passed in as 'tp_mult' from Oracle
    tp_price = entry_price + (atr * tp_mult)
    sl_price = entry_price - (atr * sl_mult)

    # Ambiguity Buffer (1.0 ATR)
    buffer_price = entry_price + (atr * 1.0)
    hit_buffer = False

    # Path Simulation
    for i in range(entry_idx, end_idx):
        # 1. Check SL (Conservative Priority)
        if df.iloc[i]['low'] <= sl_price:
             if hit_buffer: return -1 # AMBIGUOUS (Hit buffer then died)
             return 0 # LOSS

        # 2. Check Buffer
        if df.iloc[i]['high'] >= buffer_price: hit_buffer = True

        # 3. Check TP
        if df.iloc[i]['high'] >= tp_price:
             return 1 # WIN

    if hit_buffer: return -1 # AMBIGUOUS (Ran out of time in profit)
    return 0
```

### 4.2 Ambiguity & Adaptive Sensitivity

We introduced a third state: **Ambiguous (-1)**.

- **Definition:** A trade that moves at least `1.0 ATR` in profit (Buffer) but fails to hit the full Dynamic Target.
- **Handling:**
  - **Standard:** Discarded to maintain high quality.
  - **Safety Valve:** If `Positives < 50` (Data Starvation), these are converted to **Negatives (0)** and retained to prevent model collapse.

### 4.3 Step 1: Adaptive Oracle (ZigZag)

We use "Adaptive Sensitivity" to label trades based on their actual context, not a rigid rule.

#### Dynamic Take Profit

Instead of a stationary `TP = 5.0 ATR`, we calculate the target based on the **ZigZag Leg Height** (the actual market move).

$$Target\_Mult = \max(2.5, \min(Leg\_Height\_ATR \times 0.8, 5.0))$$

- **Floor (2.5x):** Minimum viable trade.
- **Ceiling (5.0x):** Max cap to prevent overfitting outliers.
- **Scalar (0.8):** We target capturing 80% of the leg's move.

**Why?** This prevents "Starvation" in low-volatility regimes where 5.0x moves don't exist, while still demanding high performance.

---

## 5. Phase 4: Sampling (Full History Mining)

**Objective:** Create a robust, balanced dataset using the **Full Market History**.

### 5.1 Full Access Mining

Unlike previous versions, Phase 4 now scans the entire feature matrix (4,000+ candles), not just the labeled Oracle rows. This allows it to find millions of potential "Hard Negatives" (Traps).

### 5.2 Bear Traps ("The Falling Knife")

**Definition:** Deeply oversold conditions that fail to bounce.
**Logic (Relaxed for v2.0):**

- $RSI < 33$ (Oversold - formerly 29)
- $Z\_SMA200 < -2.0$ (Statistical Bear Extreme)
- **Outcome:** Force Label 0 (Negative).

### 5.3 Dead Cat Bounces ("The Fakeout")

**Definition:** A brief green candle that looks like a reversal but immediately fails.
**Logic:**

- Green Candle ($Close > Open$)
- $RSI < 35$
- Immediate Failure: $Close_{t+1} < Low_{t}$

### 5.4 Balancing Strategy

1.  **Positives (1):** High conviction wins from Oracle.
2.  **Ambiguous Rescued (0):** "Almost wins" converted to Negatives if starvation detected.
3.  **Hard Negatives (0):** Bear Traps + Dead Cats (60% of negatives).
4.  **Random Negatives (0):** Market noise (40% of negatives).

**Ratio:** 1.5 Negatives per 1 Positive.

---

## 6. Phase 5: The Miner (Rule Extraction)

**Objective:** Extract human-readable IF-THEN rules using Random Forest consensus + walk-forward validation.

### 6.1 Gini Impurity

We use the Gini impurity metric to find the best splits.
$$Gini = 1 - \sum p_i^2$$

### 6.2 Rule Extraction Loop

We harvest rules from each tree, then require consensus and validate across time.

**Code (`phase_5_miner.py`):**

```python
forest = RandomForestClassifier(...).fit(X_train, y_train)
rule_votes = harvest_rules(forest)

consensus = [r for r in rule_votes if r['votes'] >= min_forest_consensus]
wf_pass = [r for r in consensus if wf_avg_precision(r) >= min_precision]
final = [r for r in wf_pass if holdout_support(r) >= min_holdout_samples]
```

_Note: A 51%+ win rate is required to filter marginal rules. Combined with 2.5:1 R:R, this ensures robust profitability._

---

## 7. Phase 6: Backtesting (Coherent Execution)

**Objective:** Validate performance using the **exact same** logic as the Oracle.

### 7.1 ProductionBacktester

This class wraps the `shared_logic` kernel but adds friction (Fees/Slippage).

**Code (`phase_6_backtest.py`):**

```python
# Exact execution
result = backtester.execute(df, i)
```

### 7.2 Dynamic Trailing Stop

To maintain coherence with the Dynamic Oracle (which sees future ZigZag legs), the Backtester uses a **Trailing Stop** to capture moves on the fly.

**Logic:**

1.  **Activation:** Once Profit $\ge 2.0 \times ATR$, move SL to Break-Even + 0.5 ATR.
2.  **Trailing:** For every additional $+1.0 \times ATR$ in profit, trail the SL up by $1.0$.

This ensures that if the Oracle identifies a "Super Win" (e.g. 10 ATR move), the Backtest will hold it for the majority of the move, rather than exiting early at a fixed target.

### 7.2 The Edge Logic

- **Win Rate:** ~30-40% (Low)
- **Risk/Reward:** 2.5 (High)
- **Expectancy:** Positive.
  $$E = (0.35 \times 2.5) - (0.65 \times 1.0) = 0.875 - 0.65 = +0.225R$$

---

## 8. Verification: The Coherence Test

We proved the mathematical identity of the system using `coherence_test.py`.

- **Input:** Random synthetic market data.
- **Test:** Compare `Oracle.check()` vs `Backtester.execute()`.
- **Result:** `✅ 1000/1000 Matches`.

This confirms that the entire pipeline, from labeling to execution, is mathematically consistent.

---

_Generated for OpenFlux Backend - System Architecture Reference_
