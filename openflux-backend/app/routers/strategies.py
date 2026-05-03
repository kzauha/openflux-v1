import os
import json
import pandas as pd
import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session
from app.database import get_session
from app.models import Strategy


def _timeframe_to_seconds(timeframe: str) -> int:
    """Convert timeframe string (e.g., 4h, 1d, 15m) to seconds."""
    tf = (timeframe or "4h").lower().strip()
    if tf.endswith("m"):
        return int(tf[:-1]) * 60
    if tf.endswith("h"):
        return int(tf[:-1]) * 3600
    if tf.endswith("d"):
        return int(tf[:-1]) * 86400
    if tf.endswith("w"):
        return int(tf[:-1]) * 604800
    return 14400  # Default 4h


def _to_seconds(ts_val: int | float) -> int:
    """Normalize timestamps to seconds. Assumes ms if value is large."""
    try:
        ts_int = int(ts_val)
    except Exception:
        return 0
    return ts_int // 1000 if ts_int > 1_000_000_000_000 else ts_int


def _resolve_trades_path(run_id: str) -> str:
    """Prefer new trades.parquet, fallback to legacy data.parquet."""
    new_path = f"data/processed/backtest_results/run_id={run_id}/trades.parquet"
    legacy_path = f"data/processed/backtest_results/run_id={run_id}/data.parquet"
    return new_path if os.path.exists(new_path) else legacy_path

router = APIRouter(prefix="/api/strategies", tags=["strategies"])

@router.get("/{strategy_id}")
def get_strategy_details(strategy_id: int, session: Session = Depends(get_session)):
    """Matches Doc Section 3: Strategy Details"""
    try:
        strat = session.get(Strategy, strategy_id)
        if not strat:
            raise HTTPException(status_code=404, detail="Strategy not found")

        # Explicitly convert to dict to ensure all fields are returned
        return {
            "id": strat.id,
            "name": strat.name,
            "symbol": strat.symbol,
            "timeframe": strat.timeframe,
            "status": strat.status,
            "user_id": strat.user_id,
            "chat_id": strat.chat_id,
            "pipeline_run_id": strat.pipeline_run_id,
            "config": json.loads(strat.config_json) if strat.config_json else None,
            "metrics_json": strat.metrics_json,
            "created_at": strat.created_at.isoformat() if strat.created_at else None,
            "completed_at": strat.completed_at.isoformat() if strat.completed_at else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

@router.get("/{strategy_id}/results")
def get_mining_results(strategy_id: int, session: Session = Depends(get_session)):
    """Matches Doc Section 4: Mining Results"""
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")

    if strat.status not in ("COMPLETED", "NO_EDGE_FOUND"):
        raise HTTPException(
            status_code=409,
            detail=f"Results not ready. Current status: {strat.status}"
        )
        
    run_id = strat.pipeline_run_id
    base_path = f"data/processed"
    
    # Paths
    paths = {
        "metrics": f"{base_path}/backtest_results/run_id={run_id}/metrics.json",
        "baseline": f"{base_path}/backtest_results/run_id={run_id}/baseline.json",
        "rules": f"{base_path}/entry_rules/run_id={run_id}/rules.json"
    }
    
    response = {
        "summary": {
            "total_trades": 0,
            "win_rate": 0.0,
            "avg_trade_return": 0.0,
            "net_profit": 0.0,
            "final_capital": 10000.0,
            "profit_factor": 0.0,
            "max_drawdown": 0.0
        },
        "baselines": {
            "strategy": {"avg_return": 0.0, "win_rate": 0.0},
            "random_baseline": {"avg_return": 0.0, "win_rate": 0.0},
            "market_baseline": {"avg_return": 0.0},
            "edge": {"vs_random": 0.0}
        },
        "rules": [],
        "feature_importances": {},
        "rules_meta": {},
        "yearly_performance": {},
        "best_rules": []
    }
    
    # Load isolated final_report.json if exists (New v5.3 Source of Truth)
    report_path = f"{base_path}/reports/run_id={run_id}/final_report.json"
    if os.path.exists(report_path):
        try:
            with open(report_path) as f:
                report_data = json.load(f)
                response["summary"].update(report_data.get("summary", {}))
                response["yearly_performance"] = report_data.get("yearly_performance", {})
                response["best_rules"] = report_data.get("best_rules", [])
                # Pass through diagnostics, status, and rules from report
                response["diagnostics"] = report_data.get("diagnostics", {})
                response["status"] = report_data.get("status", "COMPLETED")
                if report_data.get("rules"):
                    response["rules"] = report_data["rules"]
                # Ensure final_capital is consistent
                response["summary"]["final_capital"] = report_data.get("summary", {}).get("final_capital", 10000.0)
        except Exception as e:
            print(f"Error loading final_report.json: {e}")

    # Load JSONs safely (Secondary/Legacy for detailed metrics)
    if os.path.exists(paths["metrics"]):
        try:
            with open(paths["metrics"]) as f:
                m = json.load(f)
                # If final_report loaded, we just supplement with fields not in final_report
                if not response["summary"].get("total_trades"):
                    total_trades = m.get("trades", 0)
                    win_rate_pct = m.get("win_rate", m.get("win_rate_pct", 0))
                    initial_capital = m.get("initial_capital", 10000.0)
                    final_capital = m.get("final_capital", initial_capital)

                    response["summary"]["total_trades"] = total_trades
                    response["summary"]["win_rate"] = win_rate_pct / 100.0 if win_rate_pct > 1 else win_rate_pct
                    response["summary"]["final_capital"] = final_capital
                    response["summary"]["net_profit"] = final_capital - initial_capital
        except Exception as e:
            print(f"Error loading metrics: {e}")

    # Derive avg_trade_return, profit_factor, max_drawdown from trades IF not in final_report
    if not response["summary"].get("profit_factor"):
        trades_path = _resolve_trades_path(run_id)
        if os.path.exists(trades_path):
            try:
                df_trades = pd.read_parquet(trades_path)
                if not df_trades.empty:
                    if "net_return_pct" in df_trades.columns:
                        avg_net_return = df_trades["net_return_pct"].mean() / 100.0
                        response["summary"]["avg_trade_return"] = avg_net_return

                        gains = df_trades[df_trades["net_return_pct"] > 0]["net_return_pct"].sum()
                        losses = df_trades[df_trades["net_return_pct"] < 0]["net_return_pct"].sum()
                        response["summary"]["profit_factor"] = (gains / abs(losses)) if losses != 0 else 0.0
                    
                    if "capital_after" in df_trades.columns:
                        equity = df_trades["capital_after"].values
                        peak = equity[0]
                        max_dd = 0.0
                        for val in equity:
                            peak = max(peak, val)
                            dd = (val - peak) / peak if peak > 0 else 0.0
                            max_dd = min(max_dd, dd)
                        response["summary"]["max_drawdown"] = max_dd
            except Exception as e:
                print(f"Error loading trades for summary: {e}")

    if os.path.exists(paths["baseline"]):
        try:
            with open(paths["baseline"]) as f: 
                b = json.load(f)
                # Map fields to match api-types.ts
                if "strategy" in b:
                    response["baselines"]["strategy"] = {
                        "avg_return": b["strategy"].get("avg_return_pct", b["strategy"].get("avg_return", 0)),
                        "win_rate": b["strategy"].get("win_rate", 0)
                    }
                if "random_baseline" in b:
                    response["baselines"]["random_baseline"] = {
                        "avg_return": b["random_baseline"].get("avg_return_pct", b["random_baseline"].get("avg_return", 0)),
                        "win_rate": b["random_baseline"].get("win_rate", 0)
                    }
                if "edge" in b:
                    edge_val = b["edge"].get("return_edge_pct", b["edge"] if isinstance(b["edge"], (int, float)) else 0)
                    response["baselines"]["edge"] = {"vs_random": edge_val}
        except Exception as e:
            print(f"Error loading baseline: {e}")

    if os.path.exists(paths["rules"]):
        try:
            with open(paths["rules"]) as f:
                rules_data = json.load(f)
                rules_list = rules_data.get("rules", [])
                response["rules"] = rules_list
                response["feature_importances"] = rules_data.get("feature_importances", {})
                response["rules_meta"] = rules_data.get("meta", {})
                if rules_list:
                    response["best_rules"] = rules_list[:5]
        except Exception as e:
            print(f"Error loading rules: {e}")

    return response

@router.get("/{strategy_id}/viz/all")
def get_visualization_monolith(strategy_id: int, session: Session = Depends(get_session)):
    """
    Combines Doc Sections 5, 6, 7, 8 into one efficient call.
    Calculates Equity Curve on the fly.
    """
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
        
    run_id = strat.pipeline_run_id
    base_path = "data/processed"
    
    # Construct raw data path (shared)
    # Note: File naming must match phase_1_data.py logic
    safe_symbol = strat.symbol.replace("/", "-")
    price_path = f"data/raw/crypto/binance_{safe_symbol}_{strat.timeframe}.parquet"
    
    paths = {
        "price": price_path,
        "pivots": f"{base_path}/zigzag_pivots/run_id={run_id}/data.parquet",
        "trades": _resolve_trades_path(run_id)
    }

    response = {
        "candles": [],
        "zigzag": [],
        "trades": [],
        "equity": []
    }

    # 1. LOAD CANDLES
    if os.path.exists(paths["price"]):
        df_price = pd.read_parquet(paths["price"])
        df_price['time'] = (df_price['timestamp'] / 1000).astype(int)
        # Return last 1500 candles for chart context
        df_viz = df_price.tail(1500).reset_index(drop=True)
        response["candles"] = df_viz[['time', 'open', 'high', 'low', 'close', 'volume']].to_dict(orient='records')
        
        # Determine time range for filtering other datasets
        if not df_viz.empty:
            min_time = df_viz.iloc[0]['time']
            max_time = df_viz.iloc[-1]['time']
    else:
        return response # No price data, return empty

    # 2. LOAD ZIGZAG
    if os.path.exists(paths["pivots"]):
        df_zz = pd.read_parquet(paths["pivots"])
        df_zz['time'] = (df_zz['timestamp'] / 1000).astype(int)
        # Filter
        df_zz = df_zz[(df_zz['time'] >= min_time) & (df_zz['time'] <= max_time)]
        response["zigzag"] = df_zz[['time', 'price', 'type']].to_dict(orient='records')

    # 3. LOAD TRADES & MARKERS
    trades_list = []
    if os.path.exists(paths["trades"]):
        df_trades = pd.read_parquet(paths["trades"])
        if not df_trades.empty:
            bar_seconds = _timeframe_to_seconds(strat.timeframe)

            if 'signal_timestamp' in df_trades.columns:
                df_trades['entry_ts'] = df_trades['signal_timestamp'].apply(_to_seconds)
                df_trades['bars_held'] = df_trades.get('bars_held', 0).fillna(0).astype(int)
                df_trades['exit_ts'] = df_trades['entry_ts'] + (df_trades['bars_held'] + 1) * bar_seconds
                if 'exit_reason' not in df_trades.columns:
                    df_trades['exit_reason'] = 'UNKNOWN'
                if 'net_return_pct' not in df_trades.columns and 'return_pct_net' in df_trades.columns:
                    df_trades['net_return_pct'] = df_trades['return_pct_net']
            
            # Normalize profit for marker coloring / equity
            if 'net_return_pct' in df_trades.columns and 'profit' not in df_trades.columns:
                sim_cap = 10000.0
                df_trades['profit'] = 0.0
                for idx, row in df_trades.iterrows():
                    pnl_amt = sim_cap * (row.get('net_return_pct', 0.0) / 100.0)
                    df_trades.at[idx, 'profit'] = pnl_amt
                    sim_cap += pnl_amt

            trades_list = df_trades.to_dict(orient='records')
            
            # Markers (Only for visible range)
            markers = []
            for _, t in df_trades.iterrows():
                if 'entry_ts' in t:
                    entry_ts = int(t['entry_ts'])
                    exit_ts = int(t['exit_ts'])
                else:
                    entry_ts = int(pd.Timestamp(t['entry_date']).timestamp())
                    exit_ts = int(pd.Timestamp(t['exit_date']).timestamp())
                
                if entry_ts >= min_time:
                    markers.append({
                        "time": entry_ts, "position": "belowBar", "color": "#2196F3", 
                        "shape": "arrowUp", "text": "BUY"
                    })
                if exit_ts >= min_time:
                    color = "#4CAF50" if t.get('profit', 0) > 0 else "#F44336"
                    reason = t.get('exit_reason', t.get('reason', t.get('result', 'EXIT')))
                    markers.append({
                        "time": exit_ts, "position": "aboveBar", "color": color, 
                        "shape": "arrowDown", "text": f"{reason}"
                    })
            response["trades"] = markers

    # 4. CALCULATE EQUITY CURVE (Doc Section 8)
    if trades_list:
        initial_capital = 10000.0 
        
        # Create a DataFrame of just timestamps from the price data
        equity_df = df_viz[['time']].copy()
        equity_df['equity'] = initial_capital
        
        # Sort trades by exit time
        if trades_list and 'exit_ts' in trades_list[0]:
            sorted_trades = sorted(trades_list, key=lambda x: x['exit_ts'])
        else:
            sorted_trades = sorted(trades_list, key=lambda x: x['exit_date'])
        
        current_cap = initial_capital
        trade_idx = 0
        
        equity_curve = []
        
        # Iterate through visible candles
        for _, row in equity_df.iterrows():
            ts = row['time']
            
            while trade_idx < len(sorted_trades):
                trade = sorted_trades[trade_idx]
                exit_ts = int(trade['exit_ts']) if 'exit_ts' in trade else int(pd.Timestamp(trade['exit_date']).timestamp())
                
                if exit_ts <= ts:
                    # profit already calculated in normalization step above
                    current_cap += trade.get('profit', 0.0)
                    trade_idx += 1
                else:
                    break
            
            equity_curve.append({"time": ts, "value": current_cap})
            
        response["equity"] = equity_curve
        
    else:
        # No trades, flat equity line
        response["equity"] = [{"time": x['time'], "value": 10000.0} for x in response["candles"]]

    return response


@router.get("/{strategy_id}/status")
def get_pipeline_status(strategy_id: int, session: Session = Depends(get_session)):
    """
    Matches Doc Section 9: Pipeline Status
    Returns detailed pipeline execution status with step-by-step progress.
    """
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    # Define pipeline steps in order
    pipeline_steps = [
        "raw_crypto_ohlcv",
        "features_matrix",
        "training_labels",
        "training_dataset",
        "entry_rules",
        "backtest_results"
    ]
    
    current_status = strat.status
    
    # Normalize legacy statuses — NO_EDGE_FOUND is a completed state
    if current_status == "NO_EDGE_FOUND":
        current_status = "COMPLETED"
    
    # Build step status based on overall pipeline status
    steps = []
    if current_status == "COMPLETED":
        # All steps completed
        steps = [{"name": step, "status": "COMPLETED"} for step in pipeline_steps]
        progress = 100
        current_step = None
    elif current_status == "FAILED":
        # Mark some as completed, current as failed, rest as skipped
        completed_upto = min(4, len(pipeline_steps))
        steps = [{"name": step, "status": "COMPLETED"} for step in pipeline_steps[:completed_upto]]
        if len(pipeline_steps) > completed_upto:
            steps.append({"name": pipeline_steps[completed_upto], "status": "FAILED"})
        for step in pipeline_steps[completed_upto + 1:]:
            steps.append({"name": step, "status": "SKIPPED"})
        progress = int((completed_upto / len(pipeline_steps)) * 100) if pipeline_steps else 0
        current_step = pipeline_steps[completed_upto] if len(pipeline_steps) > completed_upto else None
    elif current_status in ["RUNNING", "STARTED"]:
        # Estimate progress based on step count
        completed_count = 3  # Estimate
        for i, step in enumerate(pipeline_steps):
            if i < completed_count:
                steps.append({"name": step, "status": "COMPLETED"})
            elif i == completed_count:
                steps.append({"name": step, "status": "RUNNING"})
            else:
                steps.append({"name": step, "status": "PENDING"})
        progress = int((completed_count / len(pipeline_steps)) * 100)
        current_step = pipeline_steps[completed_count]
    else:
        # PENDING or other
        steps = [{"name": step, "status": "PENDING"} for step in pipeline_steps]
        progress = 0
        current_step = pipeline_steps[0]
    
    response = {
        "strategy_id": strat.id,
        "pipeline_run_id": strat.pipeline_run_id,
        "status": current_status,
        "current_step": current_step,
        "steps": steps,
        "progress": progress,
        "started_at": strat.created_at.isoformat() if strat.created_at else None,
    }
    
    if current_status == "COMPLETED" and strat.completed_at:
        response["completed_at"] = strat.completed_at.isoformat()
    elif current_status == "FAILED":
        response["failed_at"] = strat.completed_at.isoformat() if strat.completed_at else None
        response["error"] = "Pipeline failed. Check logs for details."
    
    # Calculate elapsed time
    if strat.created_at:
        from datetime import datetime
        elapsed = (datetime.utcnow() - strat.created_at).total_seconds()
        response["elapsed_seconds"] = int(elapsed)
    
    return response


@router.get("/{strategy_id}/viz/candles")
def get_candles(strategy_id: int, session: Session = Depends(get_session)):
    """
    Matches Doc Section 5: Visualization - Candles
    Returns OHLCV data for TradingView Lightweight Charts.
    """
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    safe_symbol = strat.symbol.replace("/", "-")
    price_path = f"data/raw/crypto/binance_{safe_symbol}_{strat.timeframe}.parquet"
    
    if not os.path.exists(price_path):
        return {"symbol": strat.symbol, "timeframe": strat.timeframe, "candles": []}
    
    df_price = pd.read_parquet(price_path)
    df_price['time'] = (df_price['timestamp'] / 1000).astype(int)
    # Ensure volume exists
    if 'volume' not in df_price.columns:
        df_price['volume'] = 0.0
        
    df_viz = df_price.tail(1000).reset_index(drop=True)
    
    return {
        "symbol": strat.symbol,
        "timeframe": strat.timeframe,
        "candles": df_viz[['time', 'open', 'high', 'low', 'close', 'volume']].to_dict(orient='records')
    }


@router.get("/{strategy_id}/viz/zigzag")
def get_zigzag(strategy_id: int, session: Session = Depends(get_session)):
    """
    Matches Doc Section 6: Visualization - ZigZag
    Returns ZigZag pivot points for chart overlay.
    """
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    run_id = strat.pipeline_run_id
    pivot_path = f"data/processed/zigzag_pivots/run_id={run_id}/data.parquet"
    
    # Get deviation from config
    config = json.loads(strat.config_json) if strat.config_json else {}
    deviation_pct = config.get("ops", {}).get("zigzag_pivots", {}).get("config", {}).get("deviation_pct", 8.0)
    
    if not os.path.exists(pivot_path):
        return {"deviation_pct": deviation_pct, "pivots": []}
    
    df_zz = pd.read_parquet(pivot_path)
    df_zz['time'] = (df_zz['timestamp'] / 1000).astype(int)
    
    return {
        "deviation_pct": deviation_pct,
        "pivots": df_zz[['time', 'price', 'type']].to_dict(orient='records')
    }


@router.get("/{strategy_id}/viz/trades")
def get_trades(strategy_id: int, rule_id: str = None, session: Session = Depends(get_session)):
    """
    Matches Doc Section 7: Visualization - Trades
    Returns trade markers for chart overlay.
    """
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    run_id = strat.pipeline_run_id
    trades_path = _resolve_trades_path(run_id)
    
    if not os.path.exists(trades_path):
        return {"total_trades": 0, "trades": []}
    
    df_trades = pd.read_parquet(trades_path)
    
    # Filter by rule_id if provided
    if rule_id and 'rule_id' in df_trades.columns:
        df_trades = df_trades[df_trades['rule_id'] == rule_id]
    
    trades = []
    
    bar_seconds = _timeframe_to_seconds(strat.timeframe)

    # Normalize return_pct_net -> return_pct
    if 'net_return_pct' in df_trades.columns:
        df_trades['return_pct'] = df_trades['net_return_pct']
    elif 'return_pct_net' in df_trades.columns:
        df_trades['return_pct'] = df_trades['return_pct_net']
    elif 'profit' in df_trades.columns and 'entry_price' in df_trades.columns:
        df_trades['return_pct'] = (df_trades['profit'] / (df_trades['entry_price'] * 1.0)) * 100

    for _, t in df_trades.iterrows():
        if 'signal_timestamp' in t:
            entry_time = _to_seconds(t['signal_timestamp'])
            bars_held = int(t.get('bars_held', 0))
            exit_time = entry_time + (bars_held + 1) * bar_seconds
            exit_reason = t.get('exit_reason', 'UNKNOWN')
        else:
            entry_time = int(pd.Timestamp(t['entry_date']).timestamp())
            exit_time = int(pd.Timestamp(t['exit_date']).timestamp())
            exit_reason = t.get('reason', t.get('result', 'UNKNOWN'))

        trades.append({
            "trade_id": int(t.get('trade_id', 0)) if 'trade_id' in t else len(trades) + 1,
            "rule_id": t.get('rule_id', 'unknown'),
            "entry_time": entry_time,
            "entry_price": float(t.get('entry_price', 0.0)),
            "exit_time": exit_time,
            "exit_price": float(t.get('exit_price', 0.0)),
            "return_pct": float(t.get('return_pct', 0.0)),
            "duration_bars": int(t.get('duration_bars', t.get('bars_held', 0))),
            "exit_reason": exit_reason
        })
    
    return {
        "total_trades": len(trades),
        "trades": trades
    }


@router.get("/{strategy_id}/viz/equity")
def get_equity(strategy_id: int, session: Session = Depends(get_session)):
    """
    Matches Doc Section 8: Visualization - Equity Curve
    Returns equity curve for performance chart.
    """
    strat = session.get(Strategy, strategy_id)
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    run_id = strat.pipeline_run_id
    trades_path = _resolve_trades_path(run_id)
    metrics_path = f"data/processed/backtest_results/run_id={run_id}/metrics.json"
    
    initial_capital = 10000.0
    
    # Load metrics if available
    if os.path.exists(metrics_path):
        with open(metrics_path) as f:
            metrics = json.load(f)
            initial_capital = metrics.get("initial_capital", 10000.0)
    
    if not os.path.exists(trades_path):
        return {
            "initial_capital": initial_capital,
            "final_capital": initial_capital,
            "max_equity": initial_capital,
            "min_equity": initial_capital,
            "max_drawdown_pct": 0.0,
            "curve": []
        }
    
    df_trades = pd.read_parquet(trades_path)
    
    if 'net_return_pct' in df_trades.columns and 'profit' not in df_trades.columns:
        df_trades['profit'] = 0.0

    bar_seconds = _timeframe_to_seconds(strat.timeframe)

    # Build equity curve
    if 'signal_timestamp' in df_trades.columns:
        df_trades['entry_ts'] = df_trades['signal_timestamp'].apply(_to_seconds)
        df_trades['bars_held'] = df_trades.get('bars_held', 0).fillna(0).astype(int)
        df_trades['exit_ts'] = df_trades['entry_ts'] + (df_trades['bars_held'] + 1) * bar_seconds
        sorted_trades = df_trades.sort_values('exit_ts').to_dict(orient='records')
    else:
        sorted_trades = df_trades.sort_values('exit_date').to_dict(orient='records')
    
    curve = []
    current_cap = initial_capital
    max_equity = initial_capital
    min_equity = initial_capital
    max_drawdown_pct = 0.0
    
    for trade in sorted_trades:
        # Calculate profit for this trade based on current_cap
        if 'net_return_pct' in trade:
            ret = trade['net_return_pct']
            profit = current_cap * (ret / 100.0)
            current_cap += profit
        elif 'return_pct_net' in trade:
            ret = trade['return_pct_net']
            profit = current_cap * (ret / 100.0)
            current_cap += profit
        elif 'profit' in trade:
            current_cap += trade['profit']
             
        max_equity = max(max_equity, current_cap)
        min_equity = min(min_equity, current_cap)
        
        drawdown = ((max_equity - current_cap) / max_equity) * 100 if max_equity > 0 else 0
        max_drawdown_pct = max(max_drawdown_pct, drawdown)
        
        exit_time = trade['exit_ts'] if 'exit_ts' in trade else int(pd.Timestamp(trade['exit_date']).timestamp())
        curve.append({
            "time": int(exit_time),
            "equity": current_cap,
            "drawdown_pct": -drawdown
        })
    
    return {
        "initial_capital": initial_capital,
        "final_capital": current_cap,
        "max_equity": max_equity,
        "min_equity": min_equity,
        "max_drawdown_pct": -max_drawdown_pct,
        "curve": curve
    }