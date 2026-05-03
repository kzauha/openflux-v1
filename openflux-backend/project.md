# OpenFlux: Crypto Strategy Mining System

**A Chat-Based Pattern Extraction & Backtesting Platform**

## Table of Contents

- Executive Summary
- Philosophy: The Hybrid Engine
- System Architecture
- Technology Stack
- Database Schema (Metadata Layer)
- File System (Data Layer)
- API Interface Design
- LLM Integration Layer
- Phase I: Data Layer (Crypto)
- Phase II: The Observer (Feature Engineering) — v2.0
- Phase III: The Oracle (Adaptive ZigZag & Confirmation Labeling) — v2.0
- Phase IV: Hard Negative Mining — v2.0
- Phase V: The Miner (Rule Extraction) — v2.0
- Phase VI: Backtesting Engine — v2.0
- Phase VII: Reporting & Visualization
- Security & Authentication
- Real-Time & WebSocket Layer
- Deployment Architecture
- Implementation Guide
- Configuration Reference
- Assumptions & Limitations
- Success Criteria
- Glossary

---

## Executive Summary

OpenFlux transforms the original Strategy Miner (a technical analysis pattern extraction system for NEPSE stocks) into a chat-based crypto strategy mining and backtesting platform.

### What Changed

| Aspect             | Strategy Miner (v1)       | OpenFlux (v2)                   |
| :----------------- | :------------------------ | :------------------------------ |
| **Asset Class**    | NEPSE Stocks (57 symbols) | Crypto (1000+ pairs via CCXT)   |
| **Interface**      | Command-line / Dagster UI | Chat-based LLM interface        |
| **Data Source**    | Local CSV files           | Binance Vision + CCXT API       |
| **Configuration**  | Manual YAML editing       | Natural language → LLM → Config |
| **Persistence**    | Single-user local files   | Multi-user SQLite + Parquet     |
| **Visualization**  | Matplotlib / Plotly       | TradingView Lightweight Charts  |
| **Authentication** | None                      | Planned (Clerk JWT)             |
| **Deployment**     | Local Python              | FastAPI + Docker                |

### What Stayed The Same

The core mining logic remains unchanged:

- The Separation of Times principle
- Feature engineering (Observer)
- Unbiased Oracle labeling (no ZigZag pre-selection)
- Random Forest rule harvest with walk-forward validation
- Backtest validation methodology

The mining pipeline is now a component within a larger system, not the entire system.

---

## Philosophy: The Hybrid Engine

This system addresses a specific architectural challenge: Combining lightweight user interactions with heavy-duty data processing.

### The Three Laws

| Law       | Statement                                        | Implementation                        |
| :-------- | :----------------------------------------------- | :------------------------------------ |
| **Law 1** | We cannot store millions of price candles in SQL | Market data lives in Parquet files    |
| **Law 2** | We cannot store user chat history in Parquet     | User state lives in SQLite            |
| **Law 3** | We cannot run mining pipelines synchronously     | Heavy compute runs in Dagster (async) |

### The Hybrid Architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                          OPENFLUX ARCHITECTURE                          │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │ 🔥 HOT LAYER (Fast Access)                                      │    │
│  │ ┌──────────────┐   ┌──────────────┐   ┌──────────────┐          │    │
│  │ │    SQLite    │   │   FastAPI    │   │    Redis     │          │    │
│  │ │  (Metadata)  │   │  (Gateway)   │   │   (Cache)    │          │    │
│  │ └──────────────┘   └──────────────┘   └──────────────┘          │    │
│  │       Users           REST API           Job Queue              │    │
│  │       Chats      WebSocket (planned)     Sessions               │    │
│  │     Strategies     Auth (planned)       Rate Limits             │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│               │                     │                                   │
│               ┌───────────┴───────────┐                                 │
│               │    pipeline_run_id    │                                 │
│               │    (The Magic Link)   │                                 │
│               └───────────┬───────────┘                                 │
│                           │                                             │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │ ❄️ COLD LAYER (Heavy Compute)                                     │    │
│  │ ┌──────────────┐   ┌──────────────┐   ┌──────────────┐          │    │
│  │ │   Parquet    │   │   Dagster    │   │  OpenRouter  │          │    │
│  │ │    (Data)    │   │  (Compute)   │   │    (LLM)     │          │    │
│  │ └──────────────┘   └──────────────┘   └──────────────┘          │    │
│  │      OHLCV             Mining              Config               │    │
│  │      Pivots           Backtest            Generation            │    │
│  │     Results           Features          Intent Parsing          │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### The Golden Rules

1.  **Database knows WHO and WHAT:** User identity, chat history, run status.
2.  **File System knows THE DETAILS:** Price data, computed features, trade logs.
3.  **The Bridge is `pipeline_run_id`:** Every file path contains the run ID.

### The Separation of Times (Preserved)

This fundamental principle carries forward:

- **The Observer (X):** Features (Past and Present only). What a trader could see at decision time. Strict causality.
- **The Oracle (Y):** Labels (Requires Future). What actually happened after the decision. Uses future data to define ideal entry points (supervised learning).
- **The Miner:** Finds correlations between Observer signals and Oracle labels.

_At runtime (live trading), the Oracle does not exist. Only Observer features are used._

---

## System Architecture

### High-Level Topology

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                                FRONTEND                                 │
│ ┌────────────────────────────────────────────────────────────────────┐  │
│ │                        React + TypeScript                          │  │
│ │ ┌──────────────┐   ┌──────────────┐   ┌──────────────────────────┐ │  │
│ │ │   Chat UI    │   │   Strategy   │   │    TradingView Charts    │ │  │
│ │ │  (Markdown)  │   │  Dashboard   │   │      (Lightweight)       │ │  │
│ │ └──────────────┘   └──────────────┘   └──────────────────────────┘ │  │
│ └────────────────────────────────────────────────────────────────────┘  │
│                   │                        │                            │
│           ┌───────┴────────────────────────┴───────┐                    │
│           │      HTTP/REST + WebSocket (planned)   │                    │
│           │     Authorization: Bearer <JWT> (planned)                 │                    │
│           └───────┬────────────────────────┬───────┘                    │
└───────────────────│────────────────────────│────────────────────────────┘
                    │                        │
┌───────────────────│────────────────────────│────────────────────────────┐
│                   │        BACKEND         │                            │
│                   │                        │                            │
│ ┌─────────────────┴────────────────────────┴──────────────────────────┐ │
│ │                           FastAPI Gateway                           │ │
│ │  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌─────────────┐    │ │
│ │  │    Chat    │  │  Strategy  │  │    Data    │  │ WebSocket (planned) │    │ │
│ │  │   Router   │  │   Router   │  │   Router   │  │   Manager   │    │ │
│ │  └──────┬─────┘  └──────┬─────┘  └──────┬─────┘  └──────┬──────┘    │ │
│ └─────────│───────────────│───────────────│───────────────│───────────┘ │
│           │               │               │               │             │
│   ┌───────┴───────────────┴───────────────┴───────────────┴─────────┐   │
│   │                         Service Layer                           │   │
│   │ ┌──────────────┐   ┌──────────────┐   ┌──────────────────────────┐  │
│   │ │     LLM      │   │   Pipeline   │   │      Visualization       │  │
│   │ │   Service    │   │   Service    │   │         Service          │  │
│   │ │ (OpenRouter) │   │   (Dagster)  │   │   (Parquet → TV Format)  │  │
│   │ └──────┬──────┘    └──────┬───────┘   └──────────────┬────────────┘ │
│   └────────│──────────────────│──────────────────────────│──────────────┘ │
│            │                  │                          │                │
│   ┌────────┴─────┐     ┌──────┴───────┐      ┌───────────┴────────────┐ │
│   │ OpenRouter API │    │   Dagster   │      │      File System       │ │
│   │  (External)  │     │    Engine    │      │         /data/         │ │
│   └──────────────┘     └──────┬───────┘      └────────────────────────┘ │
│                               │                           ▲             │
│                               │     ┌─────────────────────┘             │
│                               ▼     ▼                                   │
│ ┌────────────────────────────────────────────────────────────────────┐  │
│ │                           STORAGE LAYER                            │  │
│ │  ┌──────────────────┐           ┌─────────────────────────────┐    │  │
│ │  │      SQLite      │           │           Parquet           │    │  │
│ │  │ ┌────────────┐   │           │ ┌───────────────────────┐   │    │  │
│ │  │ │ users      │   │           │ │ raw_crypto_ohlcv/     │   │    │  │
│ │  │ │ chats      │   │◄─run_id──►│ │ features_matrix/      │   │    │  │
│ │  │ │ strategies │   │           │ │ zigzag_pivots/        │   │    │  │
│ │  │ │ messages   │   │           │ │ backtest_results/     │   │    │  │
│ │  │ └────────────┘   │           │ └───────────────────────┘   │    │  │
│ │  └──────────────────┘           └─────────────────────────────┘    │  │
│ └────────────────────────────────────────────────────────────────────┘  │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Technology Stack

### Core Components

| Layer             | Component          | Technology              | Justification                                           |
| :---------------- | :----------------- | :---------------------- | :------------------------------------------------------ |
| **API**           | Web Framework      | FastAPI                 | Native async, Pydantic validation, auto-docs            |
| **API**           | ASGI Server        | Uvicorn                 | High performance, production-ready                      |
| **Database**      | Relational         | SQLite                  | Single-file, zero-config, fast for low-write workloads  |
| **Database**      | ORM                | SQLModel                | Combines Pydantic + SQLAlchemy; FastAPI-native          |
| **Orchestration** | Pipeline Engine    | Dagster                 | Asset-based lineage, dependency tracking, observability |
| **Cache**         | In-Memory          | Redis (planned)         | Job queue, sessions, rate limiting                      |
| **Auth**          | Identity Provider  | Clerk (planned)         | Offloads JWT, user management, security                 |
| **LLM**           | Language Model     | OpenRouter (HTTP)       | JSON-mode intent parsing with model flexibility         |
| **Data**          | File Format        | Apache Parquet          | Columnar, compressed, fast analytics                    |
| **Data**          | Crypto API         | CCXT                    | Unified API for 100+ exchanges                          |
| **Data**          | Historical         | Binance Vision          | Free bulk historical data (no rate limits)              |
| **Indicators**    | Technical Analysis | pandas-ta               | Extensive indicator library, pandas-native              |
| **Mining**        | ML                 | scikit-learn            | Random forest, walk-forward validation                   |
| **Visualization** | Charts             | TradingView Lightweight | Fast, lightweight, industry-standard                    |

### Decisions

1.  **SQLite vs PostgreSQL:** SQLite chosen for MVP. The database stores only lightweight metadata (users, chats, strategy refs). All heavy data lives in Parquet files. Migration path to PostgreSQL exists via SQLAlchemy.
2.  **LEAN vs Custom Backtester:** Custom Python backtest kept for MVP to maintain Phase I architecture. LEAN integration reserved for Phase II.

### Version Requirements

```toml
[tool.poetry.dependencies]
python = "^3.11"
fastapi = "^0.109.0"
uvicorn = "^0.27.0"
sqlmodel = "^0.0.14"
dagster = "^1.6.0"
pandas = "^2.1.0"
pyarrow = "^15.0.0"
ccxt = "^4.2.0"
pandas-ta = "^0.3.14b"
scikit-learn = "^1.4.0"
redis = "^5.0.0"
httpx = "^0.26.0"
pydantic = "^2.5.0"
python-jose = "^3.3.0" # JWT handling
google-genai = "^0.3.0"
```

---

## Database Schema (Metadata Layer)

All relational data lives in SQLite via SQLModel.

### Entity Relationship Diagram

```text
┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│    users    │       │    chats    │       │  messages   │
├─────────────┤       ├─────────────┤       ├─────────────┤
│ id (PK)     │◄──┐   │ id (PK)     │◄──┐   │ id (PK)     │
│ clerk_id    │   │   │ user_id(FK) │───┘   │ chat_id(FK) │────┐
│ email       │   │   │ title       │       │ role        │    │
│ tier        │   │   │ created_at  │       │ content     │    │
│ created_at  │   │   └─────────────┘       │ config_json │    │
└─────────────┘   │                         │ created_at  │    │
      │           │                         └─────────────┘    │
      │           │                                ▲           │
      │           │                                │           │
      │           ▼                                │           │
      │     ┌─────────────┐                        │           │
      │     │ strategies  │──────────────┘         │           │
      │     ├─────────────┤                        │           │
      │     │ id (PK)     │                        │           │
      └───  │ user_id(FK) │                        │           │
            │ chat_id(FK) │──────────────────────────┘         │
            │ pipeline_   │                                    │
            │ run_id      │────────► File System Link          │
            │ config_json │                                    │
            │ status      │                                    │
            │ metrics_json│                                    │
            │ created_at  │                                    │
            │ completed_at│                                    │
            └─────────────┘                                    │
```

_(Code definitions for `users`, `chats`, `messages`, and `strategies` omitted for brevity but follow the structure above.)_

---

## File System (Data Layer)

All heavy data is stored in Parquet format, partitioned by `run_id`.

### Directory Structure

```text
/data/
├── raw/                      # Downloaded from exchanges
│   └── crypto_ohlcv/
│       └── {exchange}/       # e.g., binance
│           └── {symbol}/     # e.g., BTC-USDT
│               └── {timeframe}/
│                   └── data.parquet
│
├── processed/                # Pipeline outputs (by run_id)
│   ├── adjusted_ohlcv/
│   │   └── run_id={uuid}/
│   ├── features_matrix/
│   │   └── run_id={uuid}/
│   ├── zigzag_pivots/
│   │   └── run_id={uuid}/
│   ├── entry_rules/
│   │   └── run_id={uuid}/
│   │       ├── rules.json
│   │       └── tree_model.joblib
│   └── backtest_results/
│       └── run_id={uuid}/
│           ├── trades.parquet
│           └── metrics.json
```

### Partitioning Strategy

- **Isolation:** Each pipeline run is fully self-contained.
- **Bridge:** `strategy.pipeline_run_id` → `/data/processed/.../run_id={id}/`

---

## API Interface Design

### Key Endpoints

#### 1. Send Chat Message (LLM + Optional Pipeline)

- **POST** `/api/chats/{chat_id}/message?text=...`
- **Purpose:** Sends a user message to the LLM. If intent is actionable, it triggers a Dagster run and creates a Strategy record.
- **Returns:** `message_id`, `role`, `content`, `action`, and optional `strategy_id`.

#### 2. Strategy Details & Results

- **GET** `/api/strategies/{id}`
- **GET** `/api/strategies/{id}/results`
- **Purpose:** Fetch metadata and mining outputs tied to a `pipeline_run_id`.

#### 3. Visualization Data

- **GET** `/api/strategies/{id}/viz/all` (preferred)
- **GET** `/api/strategies/{id}/viz/candles`
- **GET** `/api/strategies/{id}/viz/zigzag`
- **GET** `/api/strategies/{id}/viz/trades`
- **GET** `/api/strategies/{id}/viz/equity`

#### 4. Pipeline Status (Polling)

- **GET** `/api/strategies/{id}/status`
- **Purpose:** Returns step-level progress for long-running Dagster runs.

---

## LLM Integration Layer

### System Prompt Strategy

The LLM (via OpenRouter) acts as a translator between natural language and the JSON Configuration Schema.

**Capabilities:**

1.  **Parse:** "RSI divergence on 4h BTC" → `{"symbol": "BTC/USDT", "timeframe": "4h", "features": {"rsi_period": 14} ...}`
2.  **Clarify:** If parameters are missing (e.g., "Which exchange?"), it asks questions.
3.  **Explain:** It generates a human-readable summary of the strategy before running.
4.  **Fallback:** If the LLM fails, a regex-based extractor builds a minimal config.

---

## Phase I: Data Layer (Crypto)

### Overview

Handles ingestion of cryptocurrency OHLCV data with optional perpetual futures funding rate features.

### Data Sources

1.  **Binance Vision (Historical):** Used for bulk backfilling (2017–Present). Fast, free, no rate limits.
2.  **CCXT (Live/Recent):** Used for recent data or exchanges not supported by Binance Vision.
3.  **Funding Rates (Perpetual Futures):** Fetched from perpetual futures markets to augment spot trading strategies with sentiment indicators.

### Dagster Asset: `raw_crypto_ohlcv`

Fetches data based on the config range, standardizes column names, and outputs a DataFrame with optional funding rate features.

#### Configuration Schema

```python
class DataConfig(Config):
    symbol: str = "BTC/USDT"                  # Trading pair
    timeframe: str = "4h"                      # Candle timeframe
    exchange_id: str = "binance"               # Exchange name
    limit: int = 1000                          # Candles per API request
    days_back: int = 365 * 2                   # Historical data range
    include_funding_rates: bool = True         # Enable funding rate features
    funding_z_score_days: int = 20             # Lookback period for Z-Score
```

#### Output Schema

The asset returns a DataFrame with the following columns:

**Base OHLCV:**

- `timestamp` (int): Unix milliseconds
- `datetime` (pd.Timestamp): UTC datetime
- `open`, `high`, `low`, `close`, `volume` (float): Standard OHLCV data

**Funding Rate Features (when enabled):**

- `fundingRate` (float): The perpetual futures funding rate (e.g., 0.0001 = 0.01%)
- `Funding_Z` (float): Time-based rolling Z-Score of funding rate

### Funding Rate Integration

#### Why Funding Rates Matter

Funding rates are periodic payments between long and short positions in perpetual futures contracts, designed to keep the futures price anchored to the spot price.

| Funding Rate          | Market Condition            | Interpretation                             |
| :-------------------- | :-------------------------- | :----------------------------------------- |
| Positive (+)          | Longs pay shorts            | Crowded long positions, bullish sentiment  |
| Negative (-)          | Shorts pay longs            | Crowded short positions, bearish sentiment |
| Extreme (abs > 0.03%) | Heavy one-sided positioning | Potential mean reversion opportunity       |

**Key Insight:** Extreme funding rates often precede price reversals because they indicate over-leveraged, crowded positioning.

#### Implementation: Time-Based Rolling Z-Score

Traditional rolling windows (`.rolling(120)`) count **rows**, which gives inconsistent time periods across different timeframes:

| Timeframe | `.rolling(120)` | Days Covered |
| --------- | --------------- | ------------ |
| 1 minute  | 120 bars        | 2 hours ❌   |
| 4 hours   | 120 bars        | 20 days ✓    |
| 1 day     | 120 bars        | 120 days ❌  |

**Solution:** Use pandas time-offset aliases (`.rolling('20D')`) to ensure consistent statistics:

```python
# Calculate Z-Score with time-based window
rolling_window = f'{z_score_days}D'  # e.g., '20D' = 20 days

rolling_mean = df['fundingRate'].rolling(rolling_window, min_periods=1).mean()
rolling_std = df['fundingRate'].rolling(rolling_window, min_periods=1).std()

df['Funding_Z'] = (df['fundingRate'] - rolling_mean) / rolling_std
```

Now the Z-Score represents "how extreme is today's funding vs the last 20 days" consistently across all timeframes.

#### Module: `funding_rates.py`

**Location:** `openflux_pipeline/assets/funding_rates.py`

**Primary Functions:**

##### `fetch_funding_history(symbol, start_timestamp, exchange_id='binance')`

Fetches the complete funding rate history from a perpetual futures exchange.

**Parameters:**

- `symbol` (str): Trading pair (e.g., 'BTC/USDT'). Automatically converts to perp format.
- `start_timestamp` (int): Unix timestamp in milliseconds
- `exchange_id` (str): Exchange name ('binance', 'bybit', 'okx')
- `max_retries` (int): Retry attempts for failed API calls (default: 3)
- `rate_limit_buffer` (float): Rate limit safety multiplier (default: 1.2)

**Returns:** DataFrame with columns:

- `timestamp`: Unix milliseconds
- `datetime`: UTC datetime
- `fundingRate`: Funding rate as decimal
- `symbol`: Perpetual symbol used

**Features:**

- ✅ Automatic pagination (fetches years of data)
- ✅ Spot → Perp symbol conversion ('BTC/USDT' → 'BTC/USDT:USDT')
- ✅ Rate limit handling with exponential backoff
- ✅ Network error resilience (3 retries)
- ✅ Progress indicators for long fetches

**Example:**

```python
from openflux_pipeline.assets.funding_rates import fetch_funding_history
import pandas as pd

start_ms = int(pd.Timestamp('2024-01-01', tz='UTC').timestamp() * 1000)
df_funding = fetch_funding_history('BTC/USDT', start_ms)
# Fetches ~1100 funding events per year (every 8 hours)
```

##### `merge_funding_features(df_ohlcv, df_funding, z_score_days=20)`

Merges sparse funding data (every 8 hours) with high-frequency OHLCV candles using time-based alignment.

**Parameters:**

- `df_ohlcv` (DataFrame): OHLCV data with `timestamp` or `datetime` column
- `df_funding` (DataFrame): Output from `fetch_funding_history()`
- `z_score_days` (int): Lookback period in **days** for Z-Score (default: 20)
- `fill_method` (str): NaN handling - 'zero', 'ffill', or 'drop' (default: 'zero')

**Returns:** Enhanced DataFrame with original OHLCV columns plus:

- `fundingRate`: The aligned funding rate (forward-filled)
- `Funding_Z`: Time-based rolling Z-Score

**Algorithm:**

1. Use `pd.merge_asof` with `direction='backward'` to align sparse funding to dense OHLCV
2. Set datetime as index for time-based rolling operations
3. Calculate rolling mean and std using `rolling('{z_score_days}D', min_periods=1)`
4. Compute Z-Score: `(current - mean) / std`
5. Handle edge cases (division by zero, infinity, NaN)

**Example:**

```python
from openflux_pipeline.assets.funding_rates import merge_funding_features

df_enhanced = merge_funding_features(
    df_ohlcv=df_4h_candles,
    df_funding=df_funding,
    z_score_days=20
)

# Result: df_enhanced has 'fundingRate' and 'Funding_Z' columns
```

#### Caching System

Funding rates are cached in `data/raw/funding/` to minimize API calls:

```
data/raw/funding/
├── binance_BTC-USDT-USDT_funding.parquet
├── binance_ETH-USDT-USDT_funding.parquet
└── binance_SOL-USDT-USDT_funding.parquet
```

**Helper Functions:**

```python
from openflux_pipeline.assets.funding_rates import (
    save_funding_history,  # Save to cache
    load_funding_history   # Load from cache
)

# Save
save_funding_history(df_funding, 'BTC/USDT', 'binance')

# Load (returns None if not cached)
df_cached = load_funding_history('BTC/USDT', 'binance')
```

#### Interpreting the Funding Z-Score

| Z-Score Range   | Interpretation                     | Trading Signal               |
| :-------------- | :--------------------------------- | :--------------------------- |
| Z > 2.0         | Extremely positive (crowded long)  | Consider short / reduce long |
| 1.0 < Z < 2.0   | Above average bullish sentiment    | Moderate long bias           |
| -1.0 < Z < 1.0  | Normal range                       | No extreme positioning       |
| -2.0 < Z < -1.0 | Below average bearish sentiment    | Moderate short bias          |
| Z < -2.0        | Extremely negative (crowded short) | Consider long / reduce short |

**Signal Construction Example:**

```python
# Mean reversion signal
df['funding_reversal'] = np.where(
    df['Funding_Z'] > 2.5, -1,   # Crowded long → expect reversal down
    np.where(df['Funding_Z'] < -2.5, 1, 0)  # Crowded short → expect reversal up
)
```

#### Error Handling

The pipeline handles funding rate fetch failures gracefully:

```python
if config.include_funding_rates:
    try:
        # Fetch and merge funding rates
        df_funding = fetch_funding_history(...)
        full_df = merge_funding_features(df_ohlcv, df_funding)
    except Exception as e:
        print(f"⚠️ Could not fetch funding rates: {e}")
        # Continue with zeros instead of failing
        full_df['fundingRate'] = 0.0
        full_df['Funding_Z'] = 0.0
```

This ensures the pipeline continues even if:

- The exchange doesn't support funding rate history
- Network errors occur
- Rate limits are exceeded
- The symbol doesn't have a perpetual market

### Incremental Data Updates

Both OHLCV and funding rate data support incremental updates:

1. **First Run:** Fetches full history based on `days_back` config
2. **Subsequent Runs:** Loads existing Parquet, fetches only new data since last timestamp
3. **Merge:** Deduplicates and sorts by timestamp
4. **Save:** Overwrites Parquet with combined dataset

This minimizes API calls and speeds up pipeline execution.

---

## Phase II: The Observer (Feature Engineering) — v2.0

### Objective

Transform raw OHLCV data into a carefully curated set of technical features that capture market state without future information leakage.

**Input:** `raw_crypto_ohlcv` (with optional `fundingRate` column)  
**Output:** `features_matrix`

### The Observer's Creed

> "The Observer sees only the past and present. Never the future."

Every calculation uses only data available at or before the current candle. This is critical for preventing data leakage that would cause overfitting.

### Feature Set (v2.0) — The Streamlined 9

After extensive testing, we've refined the feature set from 15+ noisy indicators down to **9 high-signal features**:

| #   | Feature       | Category   | Formula                                | Range    | Purpose                         |
| --- | ------------- | ---------- | -------------------------------------- | -------- | ------------------------------- |
| 1   | `RSI_14`      | Momentum   | Standard RSI(14)                       | 0-100    | Overbought/Oversold detection   |
| 2   | `Funding_Z`   | Sentiment  | `(FundingRate - EMA_169) / StdDev_169` | -∞ to +∞ | Leverage crowding detector      |
| 3   | `Dist_SMA50`  | Trend      | `(Close - SMA_50) / SMA_50`            | -1 to +1 | Medium-term trend position      |
| 4   | `Dist_SMA200` | Regime     | `(Close - SMA_200) / SMA_200`          | -1 to +1 | Bull/Bear market regime         |
| 5   | `ATR_14`      | Volatility | Standard ATR(14)                       | 0 to +∞  | Absolute volatility (for stops) |
| 6   | `ATR_Ratio`   | Volatility | `ATR_14 / Close`                       | 0 to 0.2 | Normalized volatility           |
| 7   | `Vol_Ratio`   | Volume     | `Volume / SMA_20(Volume)`              | 0 to +∞  | Relative volume surge           |
| 8   | `New_50_Low`  | Structure  | `1 if Low == min(Low, 50 bars)`        | 0 or 1   | Capitulation detector           |
| 9   | `Is_Weekend`  | Time       | `1 if Saturday or Sunday`              | 0 or 1   | Liquidity seasonality           |

### Removed Features (v1.0 → v2.0)

The following were removed after analysis showed they added noise without predictive value:

| Removed                  | Reason                                                           |
| ------------------------ | ---------------------------------------------------------------- |
| `Stoch_K`, `Stoch_D`     | Redundant with RSI; adds noise in trending markets               |
| `ROC_10`                 | Highly correlated with price momentum; RSI captures same signal  |
| `BB_PctB`                | Lagging; Dist_SMA provides cleaner trend signal                  |
| `MACD_Hist`              | Too noisy in crypto; regime detection via Dist_SMA200 is cleaner |
| `ADX_14`                 | Trend strength less important than trend position for entries    |
| `Body_Pct`, `Shadow_Pct` | Candle patterns unreliable in 4H+ timeframes                     |

### Feature Deep Dives

#### 1. RSI_14 (Momentum Oscillator)

```
RSI = 100 - (100 / (1 + RS))
RS = Average Gain / Average Loss (over 14 periods)
```

**Trading Logic:**

- `RSI < 30`: Oversold territory (potential buy zone)
- `RSI > 70`: Overbought territory (potential sell zone)
- `RSI < 25`: Extreme oversold (capitulation likely)

**Code:**

```python
from ta.momentum import RSIIndicator
rsi = RSIIndicator(close=df['close'], window=14)
df['RSI_14'] = rsi.rsi()
```

#### 2. Funding_Z (Leverage Sentiment) — CRITICAL INNOVATION

This is our most unique feature. It detects **crowded positioning** in perpetual futures markets.

**The Problem:**
Funding rates are periodic (every 8 hours), but we need to know if the _current_ funding rate is extreme relative to history.

**The Solution: Long-Term Z-Score**

```python
# EMA-169 captures ~1 month of funding history
ema_169 = funding_rate.ewm(span=169, adjust=False).mean()

# Rolling StdDev over 169 periods
std_169 = funding_rate.rolling(window=169, min_periods=1).std()

# Z-Score: How many standard deviations from the mean?
Funding_Z = (funding_rate - ema_169) / std_169
```

**Interpretation:**

| Z-Score     | Interpretation               | Market Implication               |
| ----------- | ---------------------------- | -------------------------------- |
| Z > +3.0    | Extreme crowded longs        | High liquidation risk for longs  |
| Z > +2.0    | Very crowded longs           | Potential short squeeze incoming |
| +1 < Z < +2 | Moderately bullish sentiment | Normal bullish bias              |
| -1 < Z < +1 | Neutral                      | No extreme positioning           |
| -2 < Z < -1 | Moderately bearish sentiment | Normal bearish bias              |
| Z < -2.0    | Very crowded shorts          | Potential long squeeze incoming  |
| Z < -3.0    | Extreme crowded shorts       | High liquidation risk for shorts |

**Why 169?**

- 169 funding periods ≈ 56 days at 8-hour intervals
- Captures medium-term positioning trends
- Smooths out daily noise while remaining responsive

**Edge Case Handling:**

```python
# Spot symbols have no funding rate
if funding_rate.abs().max() == 0:
    return pd.Series(0.0, index=funding_rate.index)

# Avoid division by zero
z_score = np.where(
    (std_funding > 0) & (~std_funding.isna()),
    (funding_rate - ema_funding) / std_funding,
    0.0
)
```

#### 3-4. Dist_SMA50 & Dist_SMA200 (Trend Position)

Measures how far price has deviated from key moving averages.

```python
# Medium-term trend (50-period SMA)
sma_50 = df['close'].rolling(50).mean()
Dist_SMA50 = (df['close'] - sma_50) / sma_50

# Long-term regime (200-period SMA)
sma_200 = df['close'].rolling(200).mean()
Dist_SMA200 = (df['close'] - sma_200) / sma_200
```

**Trading Logic:**

| Dist_SMA200 | Market Regime                      |
| ----------- | ---------------------------------- |
| > 0         | Bull Market (price above 200 SMA)  |
| > +0.20     | Extended bull (20%+ above 200 SMA) |
| < 0         | Bear Market (price below 200 SMA)  |
| < -0.10     | Deep bear (10%+ below 200 SMA)     |

#### 5-6. ATR_14 & ATR_Ratio (Volatility)

**ATR_14** (Absolute): Used for stop-loss calculation  
**ATR_Ratio** (Normalized): Used as ML feature

```python
from ta.volatility import AverageTrueRange

atr = AverageTrueRange(high=df['high'], low=df['low'], close=df['close'], window=14)
df['ATR_14'] = atr.average_true_range()
df['ATR_Ratio'] = df['ATR_14'] / df['close']
```

**Typical Values:**

- `ATR_Ratio < 0.02`: Low volatility (2% daily range)
- `ATR_Ratio = 0.03-0.05`: Normal crypto volatility
- `ATR_Ratio > 0.08`: High volatility / capitulation

#### 7. Vol_Ratio (Volume Surge)

Detects abnormal volume relative to recent average.

```python
vol_sma_20 = df['volume'].rolling(20).mean()
df['Vol_Ratio'] = df['volume'] / (vol_sma_20 + 1e-9)
```

**Trading Logic:**

- `Vol_Ratio < 0.5`: Dead volume (avoid)
- `Vol_Ratio = 1.0`: Average volume
- `Vol_Ratio > 2.0`: Volume surge (potential breakout)
- `Vol_Ratio > 3.0`: Extreme volume (capitulation or climax)

#### 8. New_50_Low (Structure Break)

Boolean flag indicating if today's low is the lowest in 50 bars.

```python
rolling_min = df['low'].rolling(window=50, min_periods=1).min()
df['New_50_Low'] = (df['low'] == rolling_min).astype(int)
```

**Why This Matters:**

- New lows often trigger stop-loss cascades
- Can indicate capitulation
- Combined with RSI < 30, signals potential reversal

#### 9. Is_Weekend (Time Seasonality)

Crypto markets have different characteristics on weekends.

```python
df['Is_Weekend'] = df['datetime'].dt.dayofweek.isin([5, 6]).astype(int)
```

**Weekend Characteristics:**

- Lower institutional volume
- Retail-dominated trading
- Higher manipulation risk
- Different funding rate dynamics

### Configuration

```python
class FeatureConfig(Config):
    # Momentum
    rsi_period: int = 14

    # Sentiment (Funding Z-Score)
    funding_ema_period: int = 169
    funding_std_period: int = 169

    # Trend
    sma_50_period: int = 50
    sma_200_period: int = 200

    # Volatility
    atr_period: int = 14

    # Volume
    volume_ma_period: int = 20

    # Structure
    lookback_for_low: int = 50
```

### Output Schema

The `features_matrix` asset outputs a DataFrame with:

**Metadata Columns:**

- `timestamp`: Unix milliseconds
- `datetime`: UTC datetime
- `symbol`: Trading pair (if present)

**OHLCV Columns (kept for downstream assets):**

- `open`, `high`, `low`, `close`, `volume`

**Feature Columns:**

- `RSI_14`, `Funding_Z`, `Dist_SMA50`, `Dist_SMA200`
- `ATR_14`, `ATR_Ratio`, `Vol_Ratio`, `New_50_Low`, `Is_Weekend`

### Warmup Period

Features require historical data to calculate. The first ~200 rows are dropped due to:

- SMA_200 needs 200 bars
- ATR_14 needs 14 bars
- EMA_169 needs ~169 bars for stability

---

## Phase III: The Oracle (Adaptive Sensitivity) — v3.0

### Objective

Using hindsight (future data), identify exactly where profitable entries occurred and label them intelligently.

**Input:** `raw_crypto_ohlcv`, `features_matrix`
**Output:** `zigzag_pivots`, `training_labels`

### The Two Critical Innovations

#### Innovation 1: Adaptive ZigZag (ATR-Based Threshold)

**The Problem:** Fixed percentage ZigZag (e.g., 5%) fails in varying volatility.
**The Solution:** `Threshold = ATR_14 × 6.0`.
This ensures we capture structurally significant moves regardless of the absolute price scale or volatility regime.

#### Innovation 2: Adaptive Sensitivity (Leg Scanning)

**The Problem:** Fixed Take Profit (e.g., 5.0 ATR) leads to "Data Starvation". It rejects perfectly valid trades because they only moved 4.0 ATRs.

**The Solution:** We scan **every candle** within a confirmed ZigZag uptrend (Leg) and check if it survives using a **Dynamic Target**.

$$Target = \max(2.5, \min(Leg\_Height\_ATR \times 0.8, 5.0))$$

**Logic:**

1.  **Identify Leg:** Find a ZigZag uptrend (Low → High).
2.  **Calculate Potential:** How many ATRs did this leg actually move?
3.  **Set Target:** We demand the trade capture **80%** of that move, but capped at 5.0x ATR and floored at 2.5x ATR.
4.  **Survival Check:** Verify if stops were safe (< 1.5 ATR) and if the Dynamic Target was hit.

### Ambiguity Processing

We verify trades relative to a "Buffer" (1.0 ATR).

- **Positive (1):** Hit Dynamic Target.
- **Ambiguous (-1):** Hit Buffer, but failed to hit Target.
- **Negative (0):** Failed immediately.

Ambiguous trades are usually discarded to ensure high quality, but can be "Rescued" (converted to Negatives) by the Safety Valve in Phase 4 if data is scarce.

### Configuration

```python
class OracleConfig(Config):
    # Adaptive ZigZag
    atr_multiplier: float = 6.0
    min_pivot_pct: float = 3.0

    # Dynamic Optimization
    max_tp_mult: float = 5.0        # Cap
    leg_objective: float = 0.8      # Target 80% of leg

    # Deduplication
    dedup_window: int = 6           # Cluster size
```

---

## Phase IV: Hard Negative Mining — v3.0

### Objective

Create a balanced training dataset by finding "Traps" in the **Full Market History**.

**Input:** `training_labels`, `features_matrix`
**Output:** `training_dataset`

### The Philosophy of Hard Negatives

Random negatives are too easy. The model needs to see examples that _look_ like buys (oversold, dip) but _are_ traps.

### Hard Negative Types (v3.0)

#### Type 1: Bear Trap 🐻

**Definition:** Oversold conditions that keep crashing.
**Criteria (Relaxed):** `(RSI < 33) AND (Dist_SMA200 < -0.10)`.

#### Type 2: Dead Cat Bounce 🐱

**Definition:** Brief green candle in a crash that fails immediately.
**Criteria:** `(Close > Open) AND (RSI < 35) AND (Next_Close < Low)`.

### Innovation: Full History Mining

Unlike v2.0, which only mined negatives from the sparse labeled dataset, v3.0 scans the **Entire Feature Matrix** (years of data). This provides millions of potential negatives, ensuring the model never runs out of "Trap" examples.

### Safety Valve: Ambiguity Rescue

**Problem:** Strict filtering can lead to "Data Starvation" (< 50 positives).
**Solution:** If `Positives < 50`, we take "Ambiguous" signals (trades that survived buffer but missed target) and convert them to **Negatives (0)** instead of discarding them. This preserves the data structure and prevents model collapse, effectively treating "mediocre wins" as "not good enough".

### Configuration

```python
class SamplingConfig(Config):
    # Bear Trap
    bear_trap_rsi_threshold: float = 33.0       # Relaxed from 29
    bear_trap_z_sma200_threshold: float = -2.0

    # Class Balancing
    balance_ratio: float = 1.5
    hard_negative_ratio: float = 0.6

    # Buffer Zone
    buffer_days: float = 0.33                   # 8 Hours (was 1 day)
    timeframe: str = "4h"
```

### Output Schema

**Features (for ML):**
`RSI_14`, `Funding_Z`, `Dist_SMA50`, `Dist_SMA200`, `ATR_14`, `ATR_Ratio`, `Vol_Ratio`, `New_50_Low`, `Is_Weekend`

**Target:**
`Label`: 1 (buy) or 0 (don't buy)

---

## Phase V: The Miner (Rule Extraction) — v3.0

### Objective

Mine robust IF-THEN rules using Random Forest consensus with walk-forward validation.

**Input:** `training_dataset`  
**Output:** `entry_rules` (JSON)

### Why Random Forest + Rules?

| Model                 | Accuracy  | Interpretability     | Why Not?                      |
| --------------------- | --------- | -------------------- | ----------------------------- |
| Neural Network        | High      | ❌ Black box         | Can't explain to trader       |
| XGBoost               | Very High | ❌ Gradient boosting | Same as above                 |
| **Random Forest**     | High      | ✅ Rule harvest      | Needs consensus + validation  |
| Single Decision Tree  | Moderate  | ✅ IF-THEN rules     | Prone to regime overfit       |

**Our Goal:** Not maximum accuracy, but maximum _actionable insight_.

### Mining Configuration

```python
class MiningConfig(Config):
    max_depth: int = 3          # Maximum tree depth (limits rule complexity)
    min_samples_leaf: int = 20  # Minimum samples per leaf (prevents overfitting)
    n_estimators: int = 50      # Number of trees in forest
    min_forest_consensus: int = 5
    n_splits: int = 4           # Walk-forward folds
    holdout_pct: float = 0.3    # Strict future test set
    min_precision: float = 0.51
    min_holdout_samples: int = 5
```

**Why `max_depth = 3`?**

- Depth 3 = Maximum 3 conditions per rule
- Example: `IF RSI < 30 AND Funding_Z < -1.5 AND Vol_Ratio > 1.5 THEN BUY`
- Deeper trees overfit to historical quirks

**Why `min_samples_leaf = 20`?**

- Each rule must have a meaningful support base
- Combined with walk-forward + holdout filters, this reduces regime-specific overfit

### Feature Exclusion

The miner excludes non-feature columns:

```python
drop_cols = [
    'timestamp', 'datetime', 'symbol', 'label', 'Label',  # Metadata
    'Pivot_Low', 'Pivot_High',                            # Execution data (not predictive)
    'open', 'high', 'low', 'close', 'volume',            # Raw OHLCV (non-stationary)
    'pnl_r', 'exit_reason', 'bars_held', 'entry_price', 'exit_price',
    'Funding_Z', 'ATR_14'
]

feature_cols = [c for c in training_dataset.columns if c not in drop_cols]
# Result: RSI_14, Funding_Z, Dist_SMA50, Dist_SMA200, ATR_14, ATR_Ratio, Vol_Ratio, New_50_Low, Is_Weekend
```

### Rule Extraction Algorithm

```python
def mine_rules_with_forest(X_train, y_train, X_holdout, y_holdout):
    forest = RandomForestClassifier(...).fit(X_train, y_train)

    # 1) Harvest rules from each tree
    rule_votes = harvest_rules(forest)

    # 2) Require consensus across trees
    consensus = [r for r in rule_votes if r['votes'] >= min_forest_consensus]

    # 3) Walk-forward validation
    wf_pass = [r for r in consensus if wf_avg_precision(r) >= min_precision]

    # 4) Holdout validation
    final = [r for r in wf_pass if holdout_support(r) >= min_holdout_samples]
    return final

            # Left branch: feature <= threshold
            recurse(left_child, conditions + [f"{feature} <= {threshold:.4f}"])

            # Right branch: feature > threshold
            recurse(right_child, conditions + [f"{feature} > {threshold:.4f}"])

    recurse(root_node, [])
    return sorted(rules, key=lambda x: x['metrics']['test_precision'], reverse=True)
```

### Output Format

```json
{
  "feature_names": ["RSI_14", "Funding_Z", "Dist_SMA50", ...],
  "global_train_acc": 0.72,
  "global_test_acc": 0.65,
  "rules": [
    {
      "rule_id": "Node_7",
      "condition_human": "RSI_14 <= 28.5 AND Funding_Z <= -1.2 AND Vol_Ratio > 1.8",
      "condition_python": "RSI_14 <= 28.5 & Funding_Z <= -1.2 & Vol_Ratio > 1.8",
      "metrics": {
        "train_precision": 0.78,
        "test_precision": 0.65,
        "train_recall": 0.15,
        "train_support": 45,
        "test_support": 18,
        "overfit_ratio": 1.20
      }
    },
    {
      "rule_id": "Node_12",
      "condition_human": "RSI_14 <= 32.0 AND New_50_Low > 0.5 AND Dist_SMA200 > -0.08",
      ...
    }
  ],
  "feature_importances": {
    "RSI_14": 0.35,
    "Funding_Z": 0.22,
    "Vol_Ratio": 0.18,
    ...
  }
}
```

### Rule Quality Metrics

| Metric              | Formula                 | Good Value | Meaning                                  |
| ------------------- | ----------------------- | ---------- | ---------------------------------------- |
| **Train Precision** | TP / (TP + FP) on train | > 0.60     | How often rule is right on training data |
| **Test Precision**  | TP / (TP + FP) on test  | > 0.35     | How often rule is right on unseen data   |
| **Overfit Ratio**   | Train / Test precision  | < 1.5      | Higher = more overfitting                |
| **Support**         | # samples matching rule | > 20       | Statistical significance                 |

---

## Phase VI: Backtesting Engine — v2.0

### Objective

Validate extracted rules with a realistic trading simulation using structure-based stops.

**Input:** `entry_rules`, `labeled_features`, `raw_crypto_ohlcv`  
**Output:** `backtest_results`, `baseline_comparison`

### The Three Key Execution Rules

#### Rule 1: Entry at Close (Not Next Open)

**Traditional Approach (v1):**

```
Signal at Bar T Close → Enter at Bar T+1 Open
```

**New Approach (v2):**

```
Signal at Bar T Close → Enter at Bar T Close
```

**Rationale:**  
The confirmation label occurs at a candle where `Close > Pivot_High`. This is already a confirmed signal—waiting for the next bar's open adds unnecessary delay and slippage.

        Entry Price ─────────────────────
                    │
                    │ Risk = Entry - SL
                    │
     Pivot_Low ─────┼────────────────────
                    │
         0.4 × ATR  │ (buffer for wicks)
                    │
     Stop Loss ─────┴────────────────────

````

**Code:**

```python
# Get Pivot_Low from labeled_features (set in Phase 3)
pivot_low = curr['Pivot_Low']
atr_14 = curr['ATR_14']

if pd.notna(pivot_low) and pivot_low > 0:
    stop_loss = pivot_low - (0.4 * atr_14)
else:
    # Fallback for rows without pivot data
    stop_loss = entry_price * (1 - atr_ratio * 2.0)
````

#### Rule 3: Take Profit = 3.3R Reward

**Formula:**

```
Risk = Entry - Stop_Loss
Take_Profit = Entry + (Risk × 3.3)
```

**Why 3.3R?**

- 3.3:1 reward-to-risk ratio
- Even with 30% win rate: `0.30 × 3.3 - 0.70 × 1 = +0.29R` (profitable)
- Targets full swing moves, not scalps

**Example:**

```
Entry Price:   $40,000
Pivot_Low:     $38,000
ATR_14:        $1,000
Stop Loss:     $38,000 - $400 = $37,600
Risk:          $40,000 - $37,600 = $2,400
Take Profit:   $40,000 + ($2,400 × 3.3) = $47,920
```

### Simulation Loop

### Simulation Loop

```python
for i in range(len(df)):
    curr = df.iloc[i]

    if in_position:
        # === CHECK EXITS ===
        # Handled by ProductionBacktester which runs the Kernel
        # ...

    # === CHECK ENTRY ===
    if not in_position and curr['Signal']:
        # Entry at Close (Rule 1)
        entry_price = curr['close'] * (1 + slippage)

        # Volatility-Based Stop (Rule 2)
        # SL_MULT = 1.5 (Shared Constant)
        atr = curr['ATR_14']
        stop_loss = entry_price - (atr * 1.5)

        # Dynamic Trailing Logic (Rule 3)
        # Handled by Kernel

        in_position = True
```

### Output Metrics

The backtest produces detailed trade records.

### Aggregate Metrics

| Metric             | Formula                     | Target           |
| ------------------ | --------------------------- | ---------------- |
| **Win Rate**       | Wins / Total Trades         | > 35% (High R:R) |
| **Avg R-Multiple** | Mean(R per trade)           | > 0.3R           |
| **Total Return**   | (Final - Initial) / Initial | > 0%             |

### Baseline Comparison

To prove the rules add value (not just the exit logic), we compare against random entries using the **same exit logic**.

### Configuration

```python
class BacktestConfig(Config):
    initial_capital: float = 10000.0

    # Costs
    fee_pct: float = 0.1                # 0.1% per side
    slippage_pct: float = 0.05          # 0.05% slippage

    # Note: SL/TP logic is defined in assets/shared/kernel.py
    # to guarantee coherence with the Oracle.
```

---

## Phase VII: Reporting & Visualization

### Objective

Assemble all artifacts into a format consumable by the Frontend and LLM.

**Output:** `final_report.json`

### Report Structure

1.  **Executive Metrics:** Win Rate, Profit Factor, Max Drawdown, Net Profit.
2.  **Equity Curve:** Time-series of account balance.
3.  **Trade List:** JSON array of all executed trades.
4.  **Rule Analysis:** Which features were most important? (Feature Importance plot data).

---

## Security & Authentication

### Authentication (Planned: Clerk)

Authentication is not wired yet. The current API endpoints are unauthenticated and use a fixed `user_id` in the chat routes. The plan is:

1.  **Frontend:** Clerk React SDK handles Sign In/Up.
2.  **Transport:** Requests include `Authorization: Bearer <token>`.
3.  **Backend:** FastAPI dependency validates the JWT and resolves `current_user`.

```python
# app/auth.py
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt

security = HTTPBearer()

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        # Verify with Clerk's JWKS (Public Key)
        payload = verify_clerk_token(token)
        return get_user_from_db(payload['sub'])
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
```

### File Security

- **Path Traversal Prevention:** Run IDs are UUIDs. Storage service validates paths are within `/data/processed`.
- **Isolation (planned):** Users can only access strategies where `strategy.user_id == current_user.id`.

---

## Real-Time & WebSocket Layer

### Architecture (Planned)

WebSocket updates are planned but not implemented yet. For now, the frontend should poll `GET /api/strategies/{id}/status` to track progress.

**Planned Channel:** `/ws/updates/{user_id}`

### Planned Flow

1.  **Frontend** connects to WebSocket on load.
2.  **Dagster** emits events during execution (via a custom Sensor or Hook).
3.  **FastAPI** receives event (via Redis Pub/Sub) and pushes to the specific user's WebSocket.

```python
# app/routers/websockets.py
from fastapi import WebSocket

class ConnectionManager:
    def __init__(self):
        # Map user_id -> List[WebSocket]
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, user_id: str):
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)

    async def send_personal_message(self, message: dict, user_id: str):
        if user_id in self.active_connections:
            for connection in self.active_connections[user_id]:
                await connection.send_json(message)
```

---

## Deployment Architecture

### Docker Compose

The system deploys as a set of containers.

```yaml
version: "3.8"

services:
  # 1. The API Gateway & Orchestrator
  api:
    build: .
    command: uvicorn app.main:app --host 0.0.0.0
    volumes:
      - ./data:/data
      - ./openflux.db:/app/openflux.db
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=sqlite:///./openflux.db
      - REDIS_URL=redis://redis:6379

  # 2. Dagster Daemon (Scheduler)
  dagster_daemon:
    build: .
    command: dagster-daemon run
    volumes:
      - ./data:/data
      - ./dagster_home:/opt/dagster/dagster_home

  # 3. Dagster Web UI (Optional, for admin)
  dagster_webserver:
    build: .
    command: dagster-webserver -h 0.0.0.0 -p 3000
    ports:
      - "3000:3000"

  # 4. Redis (Job Queue / PubSub)
  redis:
    image: redis:alpine
```

---

## Configuration Reference

All mining parameters are passed as a JSON object in the pipeline run configuration.

| Section      | Parameter               | Default    | Description                       |
| :----------- | :---------------------- | :--------- | :-------------------------------- |
| **Data**     | `symbol`                | "BTC/USDT" | Trading pair                      |
|              | `timeframe`             | "4h"       | Bar interval                      |
|              | `exchange_id`           | "binance"  | Exchange name                     |
|              | `days_back`             | 730        | Historical data range (days)      |
|              | `include_funding_rates` | true       | Enable funding rate features      |
|              | `funding_z_score_days`  | 20         | Funding Z-Score lookback (days)   |
| **ZigZag**   | `deviation_pct`         | 5.0        | Min move to define a pivot        |
|              | `min_move_pct`          | 8.0        | Min return for a "Qualified Move" |
| **Features** | `rsi_period`            | 14         | Lookback for RSI                  |
|              | `...`                   | ...        | (See Phase II)                    |
| **Mining**   | `max_depth`             | 3          | Tree depth                        |
|              | `min_samples_leaf`      | 20         | Min samples per rule              |
| **Backtest** | `stop_loss_pct`         | 5.0        | Fixed stop loss                   |
|              | `take_profit_pct`       | 15.0       | Fixed take profit                 |
|              | `max_holding_bars`      | 48         | Time stop (candles)               |

### Example Run Configuration

```yaml
ops:
  raw_crypto_ohlcv:
    config:
      symbol: "BTC/USDT"
      timeframe: "4h"
      exchange_id: "binance"
      days_back: 730
      include_funding_rates: true
      funding_z_score_days: 20

  feature_engineering:
    config:
      rsi_period: 14
      stochastic_period: 14
      # ... other feature configs

  zigzag_labeling:
    config:
      deviation_pct: 5.0
      min_move_pct: 8.0
```

---

## Assumptions and Limitations

### Assumptions

1.  **Liquidity:** Strategy assumes infinite liquidity at the `Open` price.
2.  **No Market Impact:** We assume our trade size doesn't move the market.
3.  **Exchange Uptime:** We assume 100% uptime (no gaps in data).

### Limitations

1.  **Long Only:** V1 only supports Long strategies (Spot). Shorting logic requires margin logic (V2).
2.  **Single Entry:** No DCA (Dollar Cost Averaging). One entry, one exit.
3.  **Static Stops:** SL/TP are fixed percentages, not dynamic (e.g., ATR-based stops are a future feature).
4.  **Survivor Bias:** If testing altcoins, delisted coins are not in the dataset unless explicitly added.

---

## Success Criteria

The system is considered successful if:

1.  **Functional:**
    - User can type "Find BTC strategy" -> System generates config -> Runs Pipeline -> Shows Chart.
    - Latency: Chat response < 3s. Pipeline run < 60s (cached data) / < 5m (fresh download).
2.  **Mining Quality:**
    - Extracted rules beat the "Random Entry" baseline in >50% of runs on high-volatility assets.
    - Overfit Ratio (Train Acc / Test Acc) < 1.3.
3.  **Reliability:**
    - Pipeline handles API failures (CCXT) gracefully with retries.
    - No "Future Leakage" in the Feature Engineering phase (validated by code review).

---

## Glossary

- **Dagster:** The orchestration engine managing the data pipeline.
- **Parquet:** A columnar storage file format, highly efficient for large time-series data.
- **ZigZag:** An indicator that filters out noise to show significant price trends.
- **Hard Negative:** A data point that looks like a buying opportunity (e.g., oversold) but results in a loss; used to "toughen" the AI.
- **Features (X):** Data available _before_ a trade decision (e.g., RSI, Volume).
- **Labels (Y):** Data available _after_ a trade decision (e.g., "Did price go up 10%?").
- **Magic Link:** The `pipeline_run_id` that connects a SQL Strategy record to a folder of Parquet files.\* **Funding Rate:** Periodic payment between long and short positions in perpetual futures contracts. Used to keep futures prices anchored to spot.
- **Funding Z-Score:** Standardized measure of funding rate extremity. Calculated using time-based rolling windows to ensure consistency across all timeframes. |Z| > 2 indicates extreme crowding.
- **Perpetual Futures:** Crypto derivatives contracts with no expiration date, maintained through funding rate mechanism.
- **Time-Based Rolling Window:** A rolling calculation that uses time periods (e.g., '20D') instead of bar counts (e.g., 120), ensuring consistent lookback periods regardless of timeframe granularity.
- **Spot Symbol:** Direct trading pair format (e.g., 'BTC/USDT') used for physical asset trades.
- **Perp Symbol:** Perpetual futures trading pair format (e.g., 'BTC/USDT:USDT') used for leveraged derivative trades.
