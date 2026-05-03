# OpenFlux API Reference

**Version:** 1.3  
**Base URL:** `http://localhost:8000`  
**Last Updated:** February 20, 2026

> **Note:** All API endpoints (except health check and WebSocket) use the `/api` prefix.

> **Auth:** Authentication is planned but not enforced in the current backend.

---

## Table of Contents

1. [Health Check](#1-health-check)
2. [Chat Management & Messaging](#2-chat-management--messaging)
3. [Strategy Details](#3-strategy-details)
4. [Mining Results](#4-mining-results)
5. [Visualization - All (Combined)](#5-visualization---all-combined)
6. [Visualization - Candles](#6-visualization---candles)
7. [Visualization - ZigZag](#7-visualization---zigzag)
8. [Visualization - Trades](#8-visualization---trades)
9. [Visualization - Equity Curve](#9-visualization---equity-curve)
10. [Pipeline Status](#10-pipeline-status)
11. [WebSocket Updates](#11-websocket-updates)

---

## 1. Health Check

**Endpoint:** `GET /`

### Response

```json
{
  "status": "online",
  "system": "OpenFlux Hybrid Engine"
}
```

---

## 2. Chat Management & Messaging

Manage chat sessions and interact with the Agentic LLM to trigger pipelines.

### 2.1 Create Chat Session

**Endpoint:** `POST /api/chats/`

Creates a new empty chat session.

#### Request

| Parameter | Type   | Location | Required | Default    | Description |
| :-------- | :----- | :------- | :------- | :--------- | :---------- |
| `title`   | string | query    | No       | "New Chat" | Chat Title  |

#### Response

```json
{
  "id": 1,
  "user_id": 1,
  "title": "New Chat",
  "created_at": "2026-02-04T12:00:00Z"
}
```

### 2.2 List Chat Sessions

**Endpoint:** `GET /api/chats/`

Returns all chat sessions for the current user, ordered by newest first.

#### Response

```json
[
  {
    "id": 2,
    "user_id": 1,
    "title": "BTC Mining Strategy",
    "created_at": "2026-02-04T12:30:00Z"
  },
  {
    "id": 1,
    "user_id": 1,
    "title": "New Chat",
    "created_at": "2026-02-04T12:00:00Z"
  }
]
```

### 2.3 Get Chat History

**Endpoint:** `GET /api/chats/{chat_id}`

Loads full message history for a specific chat.

#### Request

| Parameter | Type | Location | Required | Description |
| :-------- | :--- | :------- | :------- | :---------- |
| `chat_id` | int  | path     | Yes      | Chat ID     |

#### Response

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

### 2.4 Send Message (Trigger Pipeline)

**Endpoint:** `POST /api/chats/{chat_id}/message`

sends a user message to the LLM. If the message contains a mining instruction, the LLM will trigger the Dagster pipeline.

#### Request

| Parameter | Type   | Location | Required | Description     |
| :-------- | :----- | :------- | :------- | :-------------- |
| `chat_id` | int    | path     | Yes      | Chat session ID |
| `text`    | string | query    | Yes      | User message    |

#### Response — Success (Pipeline Started)

```json
{
  "message_id": 42,
  "role": "assistant",
  "content": "✅ **Mining Started!**\nRun ID: `a1b2c3d4`\nSymbol: `BTC/USDT`\n\nView progress at: http://localhost:3001",
  "strategy_id": 1,
  "action": "RUN_STRATEGY"
}
```

#### Response — Clarification Needed

```json
{
  "message_id": 43,
  "role": "assistant",
  "content": "Which symbol would you like to mine? BTC, ETH, or something else?",
  "strategy_id": null,
  "action": "CLARIFY"
}
```

#### Action Types

| Action         | Description                                              |
| :------------- | :------------------------------------------------------- |
| `RUN_STRATEGY` | Pipeline was triggered (check `strategy_id` for success) |
| `CLARIFY`      | LLM needs more information from user                     |
| `NONE`         | General conversation, no action needed                   |

---

## 3. Strategy Details

**Endpoint:** `GET /api/strategies/{id}`

### Request

| Parameter | Type | Location | Required | Description |
| :-------- | :--- | :------- | :------- | :---------- |
| `id`      | int  | path     | Yes      | Strategy ID |

### Response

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

### Status Values

| Status      | Description                                |
| :---------- | :----------------------------------------- |
| `PENDING`   | Strategy created, pipeline not yet started |
| `RUNNING`   | Pipeline is executing                      |
| `COMPLETED` | Pipeline finished successfully             |
| `FAILED`    | Pipeline encountered an error              |
| `STARTED`   | Pipeline started (treated as running)      |

---

## 4. Mining Results

**Endpoint:** `GET /api/strategies/{id}/results`

### Request

| Parameter | Type | Location | Required | Description |
| :-------- | :--- | :------- | :------- | :---------- |
| `id`      | int  | path     | Yes      | Strategy ID |

### Response

```json
{
  "summary": {
    "total_trades": 195,
    "win_rate": 0.3846,
    "avg_trade_return": 0.00433,
    "net_profit": -1416.51,
    "final_capital": 8583.49,
    "profit_factor": 1.12,
    "max_drawdown": -0.15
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
    "market_baseline": {
      "avg_return": 1.758
    },
    "edge": {
      "vs_random": 0.19
    }
  },
  "rules": [
    {
      "rule_id": "Node_6",
      "condition_human": "Lower_Shadow_Pct > 0.2972 AND RSI_14 > 34.7259",
      "condition_python": "Lower_Shadow_Pct > 0.2972 & RSI_14 > 34.7259",
      "metrics": {
        "train_precision": 0.913,
        "test_precision": 0.714,
        "train_recall": 0.583,
        "train_support": 23,
        "test_support": 7,
        "overfit_ratio": 1.28
      }
    }
  ],
  "rules_meta": {},
  "feature_importances": {
    "RSI_14": 0.336,
    "Lower_Shadow_Pct": 0.664
  },
  "yearly_performance": {
    "2024": 3.2612,
    "2025": 0.4808
  },
  "best_rules": []
}
```

### Metric Definitions

| Metric           | Description                                      |
| :--------------- | :----------------------------------------------- |
| `win_rate`       | Percentage of profitable trades (0.0 - 1.0)      |
| `profit_factor`  | Gross profit / Gross loss (>1.0 is profitable)   |
| `max_drawdown`   | Largest peak-to-trough decline (negative value)  |
| `overfit_ratio`  | Train accuracy / Test accuracy (<1.5 is healthy) |
| `edge.vs_random` | Strategy avg return - Random baseline avg return |

---

## 5. Visualization - All (Combined)

**Endpoint:** `GET /api/strategies/{id}/viz/all`  
**Purpose:** Combined endpoint for efficient loading of all visualization data in one request.

> **Recommended:** Use this endpoint instead of individual viz endpoints when you need all chart data.

### Request

| Parameter | Type | Location | Required | Description |
| :-------- | :--- | :------- | :------- | :---------- |
| `id`      | int  | path     | Yes      | Strategy ID |

### Response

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
  "zigzag": [
    {
      "time": 1609459200,
      "price": 28690.17,
      "type": "LOW"
    }
  ],
  "trades": [
    {
      "time": 1615766400,
      "position": "belowBar",
      "color": "#2196F3",
      "shape": "arrowUp",
      "text": "BUY"
    }
  ],
  "equity": [
    {
      "time": 1609459200,
      "value": 10000.0
    }
  ]
}
```

> **Note:** The `trades` array in this endpoint contains chart markers (BUY/EXIT), not the detailed trade list.

---

## 6. Visualization - Candles

**Endpoint:** `GET /api/strategies/{id}/viz/candles`  
**Purpose:** OHLCV data for TradingView Lightweight Charts

### Response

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

> **Note:** `time` is Unix timestamp in **seconds** (TradingView format).

---

## 7. Visualization - ZigZag

**Endpoint:** `GET /api/strategies/{id}/viz/zigzag`  
**Purpose:** ZigZag pivot points for chart overlay

### Response

```json
{
  "deviation_pct": 8.0,
  "pivots": [
    {
      "time": 1609459200,
      "price": 28690.17,
      "type": "LOW"
    }
  ]
}
```

### Pivot Types

| Type   | Description                           | Chart Marker      |
| :----- | :------------------------------------ | :---------------- |
| `LOW`  | Local minimum (buy signal candidate)  | Green triangle up |
| `HIGH` | Local maximum (sell signal candidate) | Red triangle down |

---

## 8. Visualization - Trades

**Endpoint:** `GET /api/strategies/{id}/viz/trades`

**Purpose:** Trade markers for chart overlay

### Request

| Parameter | Type   | Location | Required | Description             |
| :-------- | :----- | :------- | :------- | :---------------------- |
| `id`      | int    | path     | Yes      | Strategy ID             |
| `rule_id` | string | query    | No       | Filter by specific rule |

### Response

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

### Exit Reasons

| Reason | Description                | Color  |
| :----- | :------------------------- | :----- |
| `TP`   | Take Profit hit            | Green  |
| `SL`   | Stop Loss hit              | Red    |
| `TIME` | Max holding period reached | Orange |

---

## 9. Visualization - Equity Curve

**Endpoint:** `GET /api/strategies/{id}/viz/equity`

**Purpose:** Equity curve for performance chart

### Response

```json
{
  "initial_capital": 10000.0,
  "final_capital": 8583.49,
  "max_equity": 12500.0,
  "min_equity": 8400.0,
  "max_drawdown_pct": -15.0,
  "curve": [
    {
      "time": 1609459200,
      "equity": 10000.0,
      "drawdown_pct": 0.0
    }
  ]
}
```

---

## 10. Pipeline Status

**Endpoint:** `GET /api/strategies/{id}/status`

**Purpose:** Poll pipeline execution status

### Response — Running

```json
{
  "strategy_id": 1,
  "pipeline_run_id": "4f3d7bf0",
  "status": "RUNNING",
  "current_step": "backtest_results",
  "steps": [
    { "name": "raw_crypto_ohlcv", "status": "COMPLETED" },
    { "name": "backtest_results", "status": "RUNNING" }
  ],
  "progress": 85,
  "started_at": "2026-01-31T10:30:00Z",
  "elapsed_seconds": 120
}
```

### Step Status Values

| Status      | Description                     |
| :---------- | :------------------------------ |
| `PENDING`   | Not yet started                 |
| `RUNNING`   | Currently executing             |
| `COMPLETED` | Finished successfully           |
| `FAILED`    | Error occurred                  |
| `SKIPPED`   | Skipped due to upstream failure |

---

## 11. WebSocket Updates

**Endpoint:** `WS /ws/updates/{user_id}`

**Purpose:** Real-time pipeline progress updates

> **Note:** WebSocket support is planned but not yet implemented. Use polling via the Pipeline Status endpoint as an alternative.

---

## Error Responses

All endpoints return errors in this format:

### 404 Not Found

```json
{
  "detail": "Strategy not found"
}
```

### 500 Internal Server Error

```json
{
  "detail": "Failed to read parquet file: FileNotFoundError"
}
```
