from typing import List, Optional
import os
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlmodel import Session, select, desc, delete
from app.database import get_session, engine
from app.models import Chat, Message, Strategy
from app.services.llm import parse_user_intent, normalize_symbol
from app.services.pipeline_executor import DirectPipelineExecutor
import json
import uuid
import threading
import logging
from datetime import datetime as dt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chats", tags=["chats"])

# --- Chat Management ---

@router.post("/", response_model=Chat)
def create_chat(title: Optional[str] = "New Chat", session: Session = Depends(get_session)):
    """Creates a new empty chat session."""
    # TODO: Get user_id from Auth dependency
    user_id = 1 
    
    new_chat = Chat(user_id=user_id, title=title)
    session.add(new_chat)
    session.commit()
    session.refresh(new_chat)
    return new_chat

@router.get("/", response_model=List[Chat])
def list_chats(session: Session = Depends(get_session)):
    """Lists all chats for the sidebar (newest first)."""
    user_id = 1 # TODO: Auth
    statement = select(Chat).where(Chat.user_id == user_id).order_by(desc(Chat.created_at))
    results = session.exec(statement)
    return results.all()

@router.get("/{chat_id}", response_model=dict)
def get_chat_history(chat_id: int, session: Session = Depends(get_session)):
    """Loads chat metadata + full message history."""
    chat = session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
        
    # Get messages sorted by time
    statement = select(Message).where(Message.chat_id == chat_id).order_by(Message.created_at)
    messages = session.exec(statement).all()
    
    return {
        "id": chat.id,
        "title": chat.title,
        "created_at": chat.created_at,
        "messages": messages
    }

@router.delete("/{chat_id}")
def delete_chat(chat_id: int, session: Session = Depends(get_session)):
    """Deletes a chat and its related records."""
    chat = session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")

    session.exec(delete(Message).where(Message.chat_id == chat_id))
    session.exec(delete(Strategy).where(Strategy.chat_id == chat_id))
    session.delete(chat)
    session.commit()
    return {"success": True}

@router.patch("/{chat_id}", response_model=Chat)
def rename_chat(chat_id: int, title: str, session: Session = Depends(get_session)):
    """Renames a chat."""
    chat = session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    chat.title = title
    session.add(chat)
    session.commit()
    session.refresh(chat)
    return chat

# --- Messaging Logic ---

def _build_full_config(custom_values: dict) -> dict:
    """
    Build full pipeline config from user-provided values.
    Merges into the pipeline_config.yaml template structure.
    """
    import yaml
    
    # Load base template
    config_path = os.path.join(os.path.dirname(__file__), "..", "..", "pipeline_config.yaml")
    with open(config_path, "r") as f:
        base_config = yaml.safe_load(f)
    
    # Override Global Config
    raw_symbol = custom_values.get("symbol", "BTC/USDT")
    base_config["resources"]["global_config"]["config"].update({
        "symbol": normalize_symbol(raw_symbol),
        "timeframe": custom_values.get("timeframe", "1h"),
        "sl_mult": float(custom_values.get("sl_mult", 1.0)),
        "tp_mult": float(custom_values.get("tp_mult", 3.0)),
        "max_bars": int(custom_values.get("max_bars", 200)),
    })
    
    # Override Data Config
    if "raw_crypto_ohlcv" in base_config.get("ops", {}):
        base_config["ops"]["raw_crypto_ohlcv"]["config"].update({
            "exchange_id": custom_values.get("exchange_id", "binance"),
            "days_back": int(custom_values.get("days_back", 730)),
        })
    
    # Override Miner Config
    if "entry_rules" in base_config.get("ops", {}):
        base_config["ops"]["entry_rules"]["config"].update({
            "max_depth": int(custom_values.get("max_depth", 5)),
            "min_samples_leaf": int(custom_values.get("min_samples_leaf", 30)),
            "n_estimators": int(custom_values.get("n_estimators", 500)),
            "n_bins": int(custom_values.get("n_bins", 5)),
            "min_forest_consensus": int(custom_values.get("min_forest_consensus", 2)),
            "n_splits": int(custom_values.get("n_splits", 4)),
            "holdout_pct": float(custom_values.get("holdout_pct", 0.3)),
            "min_precision": float(custom_values.get("min_precision", 0.51)),
            "min_holdout_samples": int(custom_values.get("min_holdout_samples", 10)),
            "similarity_threshold": float(custom_values.get("similarity_threshold", 0.75)),
            "n_jobs": int(custom_values.get("n_jobs", 2)),
        })
    
    # Override Backtest Config
    if "backtest_results" in base_config.get("ops", {}):
        base_config["ops"]["backtest_results"]["config"].update({
            "initial_capital": float(custom_values.get("initial_capital", 10000)),
            "fee_pct": float(custom_values.get("fee_pct", 0.05)),
            "slippage_pct": float(custom_values.get("slippage_pct", 0.05)),
        })
    
    return base_config


def _run_pipeline_background(strategy_id: int, config: dict):
    """
    Run pipeline in a background thread with its own DB session.
    This avoids using the request-scoped session which closes after response.
    """
    with Session(engine) as bg_session:
        strat = bg_session.get(Strategy, strategy_id)
        if not strat:
            logger.error(f"Strategy {strategy_id} not found in background thread")
            return
        try:
            executor = DirectPipelineExecutor(config, run_id=strat.pipeline_run_id)
            result = executor.run()
            pipeline_status = result.get("status", "FAILED")
            # NO_EDGE_FOUND means the pipeline finished successfully but found no rules.
            # Map it to COMPLETED for the DB so frontend polling stops correctly.
            if pipeline_status == "NO_EDGE_FOUND":
                strat.status = "COMPLETED"
            else:
                strat.status = pipeline_status
            strat.metrics_json = json.dumps(result.get("report", {}), default=str)
            if strat.status == "COMPLETED":
                strat.completed_at = dt.utcnow()
            bg_session.add(strat)
            bg_session.commit()
            
            # Save results summary as a chat message so it persists across sessions
            _save_results_message(bg_session, strat)
            
            logger.info(f"Pipeline completed for strategy {strategy_id}: {strat.status}")
        except Exception as e:
            logger.error(f"Pipeline failed for strategy {strategy_id}: {e}")
            strat.status = "FAILED"
            bg_session.add(strat)
            bg_session.commit()
            
            # Save failure message to chat
            fail_msg = Message(
                chat_id=strat.chat_id,
                role="assistant",
                content=f"**Pipeline failed.** Error: {str(e)}"
            )
            bg_session.add(fail_msg)
            bg_session.commit()


def _save_results_message(session: Session, strat: Strategy):
    """
    Build a clean results summary and save it as an assistant message in the chat.
    Per-rule stats + combined backtest summary.
    """
    try:
        run_id = strat.pipeline_run_id
        base_path = "data/processed"
        report_path = f"{base_path}/reports/run_id={run_id}/final_report.json"
        
        rules = []
        per_rule_bt = []
        status = strat.status
        
        backtest_metrics = {}
        summary = {}
        
        # Load final report
        if os.path.exists(report_path):
            with open(report_path) as f:
                report_data = json.load(f)
                rules = report_data.get("rules", [])
                per_rule_bt = report_data.get("per_rule_backtest", [])
                backtest_metrics = report_data.get("backtest_metrics", {})
                summary = report_data.get("summary", {})
                status = report_data.get("status", status)
        
        # Fallback: load per_rule from metrics.json
        if not per_rule_bt:
            metrics_path = f"{base_path}/backtest_results/run_id={run_id}/metrics.json"
            if os.path.exists(metrics_path):
                with open(metrics_path) as f:
                    m = json.load(f)
                    per_rule_bt = m.get("per_rule", [])
        
        # Index backtest results by rule_id
        bt_by_rule = {pr['rule_id']: pr for pr in per_rule_bt}
        
        # Build message text
        if status == "NO_EDGE_FOUND" or not rules:
            lines = [
                "**No Tradeable Edge Found**",
                "",
                "The pipeline ran successfully but no rules survived validation.",
            ]
        else:
            lines = [
                "**Mining Complete**",
            ]
            
            for i, rule in enumerate(rules):
                m = rule.get("metrics", {})
                rule_id = rule.get("rule_id", f"RF_{i:02d}")
                condition = rule.get("condition_human") or rule.get("condition_python") or "--"
                ho_prec = m.get("holdout_precision", 0)
                ho_avg_r = m.get("holdout_avg_r", 0)
                forest_votes = m.get("forest_votes", 0)
                
                # Get per-rule backtest stats
                bt = bt_by_rule.get(rule_id, {})
                bt_trades = bt.get("trades", 0)
                bt_wr = bt.get("win_rate", 0)
                bt_roi = bt.get("net_roi_pct", 0)
                bt_sharpe = bt.get("sharpe", 0)
                bt_avg_r = bt.get("avg_r", 0)
                
                lines.append("")
                lines.append(f"Rule {i + 1}: {condition}")
                lines.append(f"  Holdout WR: {ho_prec * 100:.1f}%  |  Avg R: {ho_avg_r:.2f}  |  Votes: {forest_votes}")
                if bt_trades > 0:
                    lines.append(f"  Backtest: {bt_trades} trades  |  WR: {bt_wr:.1f}%  |  Sharpe: {bt_sharpe:.2f}  |  ROI: {bt_roi:+.1f}%")
                else:
                    lines.append(f"  Backtest: No trades")
            
            # Combined backtest summary
            bt_total = backtest_metrics.get("trades", 0)
            if bt_total > 0:
                bt_wins = backtest_metrics.get("wins", 0)
                bt_losses = backtest_metrics.get("losses", 0)
                bt_wr_all = backtest_metrics.get("win_rate", 0)
                bt_ret = backtest_metrics.get("return_pct", 0)
                bt_sharpe_all = backtest_metrics.get("sharpe_ratio", 0)
                bt_avg_r_all = backtest_metrics.get("avg_r", 0)
                bt_pf = summary.get("profit_factor", 0)
                bt_mdd = summary.get("max_drawdown", 0)
                bt_final = backtest_metrics.get("final_capital", 0)
                bt_init = backtest_metrics.get("initial_capital", 10000)
                lines.append("")
                lines.append("BACKTEST")
                lines.append(f"  {bt_total} trades  |  {bt_wins}W / {bt_losses}L  |  WR: {bt_wr_all:.1f}%")
                lines.append(f"  Avg R: {bt_avg_r_all:.2f}  |  Sharpe: {bt_sharpe_all:.2f}  |  PF: {bt_pf:.2f}")
                lines.append(f"  ROI: {bt_ret:+.1f}%  |  Max DD: {bt_mdd * 100:.1f}%  |  Final: ${bt_final:,.0f}")
        
        content = "\n".join(lines)
        
        results_msg = Message(
            chat_id=strat.chat_id,
            role="assistant",
            content=content
        )
        session.add(results_msg)
        session.commit()
        
    except Exception as e:
        logger.error(f"Failed to save results message for strategy {strat.id}: {e}")


def _start_pipeline(strategy_id: int, config: dict, strat: Strategy, session: Session) -> str:
    """
    Start a pipeline run in a background thread. Returns status message.
    """
    global_cfg = config.get("resources", {}).get("global_config", {}).get("config", {})
    symbol = global_cfg.get("symbol", "Unknown")
    timeframe = global_cfg.get("timeframe", "Unknown")
    
    # Run in background thread with its own session
    runner_thread = threading.Thread(
        target=_run_pipeline_background,
        args=(strategy_id, config),
        daemon=True
    )
    runner_thread.start()

    # Build clean config summary for the user
    data_cfg = config.get("ops", {}).get("raw_crypto_ohlcv", {}).get("config", {})
    miner_cfg = config.get("ops", {}).get("entry_rules", {}).get("config", {})
    bt_cfg = config.get("ops", {}).get("backtest_results", {}).get("config", {})

    lines = [
        f"\n\nRun started: **{symbol} {timeframe}**",
        f"",
        f"KERNEL",
        f"  SL: {global_cfg.get('sl_mult', 1.0)} ATR  |  TP: {global_cfg.get('tp_mult', 3.0)} ATR  |  Time Limit: {global_cfg.get('max_bars', 200)} bars",
        f"",
        f"MINER",
        f"  Trees: {miner_cfg.get('n_estimators', 500)}  |  Depth: {miner_cfg.get('max_depth', 5)}  |  Bins: {miner_cfg.get('n_bins', 5)}",
        f"  Consensus: {miner_cfg.get('min_forest_consensus', 2)}  |  Min Precision: {miner_cfg.get('min_precision', 0.51)}",
        f"  Holdout: {float(miner_cfg.get('holdout_pct', 0.3)) * 100:.0f}%  |  Min HO Samples: {miner_cfg.get('min_holdout_samples', 10)}",
        f"",
        f"DATA & BACKTEST",
        f"  Lookback: {data_cfg.get('days_back', 730)} days  |  Capital: ${bt_cfg.get('initial_capital', 10000):,.0f}",
        f"  Fees: {bt_cfg.get('fee_pct', 0.05)}%  |  Slippage: {bt_cfg.get('slippage_pct', 0.05)}%",
        f"",
        f"Processing in background...",
    ]
    return "\n".join(lines)


def _merge_configs(llm_config: dict, custom_config: dict) -> dict:
    """
    Merge LLM-extracted config with panel custom config.
    LLM provides: symbol, timeframe (extracted from chat text)
    Panel provides: risk params, miner params, backtest params
    Panel overrides LLM only for fields that are explicitly set.
    """
    config = _build_full_config(custom_config)
    
    # Preserve LLM-extracted symbol/timeframe if panel has defaults
    llm_global = llm_config.get("resources", {}).get("global_config", {}).get("config", {})
    panel_symbol = custom_config.get("symbol", "BTC/USDT")
    panel_timeframe = custom_config.get("timeframe", "1h")
    
    # If panel symbol is default BTC/USDT and LLM extracted something else, prefer LLM
    if panel_symbol == "BTC/USDT" and llm_global.get("symbol") and llm_global["symbol"] != "BTC/USDT":
        config["resources"]["global_config"]["config"]["symbol"] = normalize_symbol(llm_global["symbol"])
    
    # If panel timeframe is default (1h or 4h) and LLM extracted a different one, prefer LLM
    if panel_timeframe in ("1h", "4h") and llm_global.get("timeframe") and llm_global["timeframe"] != panel_timeframe:
        config["resources"]["global_config"]["config"]["timeframe"] = llm_global["timeframe"]
    
    return config


@router.post("/{chat_id}/message")
async def send_message(
    chat_id: int, 
    text: str,
    custom_config: Optional[dict] = Body(default=None),
    session: Session = Depends(get_session)
):
    """
    Send message and optionally trigger pipeline with custom config.
    
    custom_config: Dictionary with keys:
      - symbol, timeframe, sl_mult, tp_mult, max_bars (Global)
      - exchange_id, days_back (Data)
      - max_depth, min_samples_leaf, n_estimators, ... (Miner)
      - initial_capital, fee_pct, slippage_pct (Backtest)
    """
    chat = session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")

    # 1. Update Chat Title if it's the first real message
    if chat.title == "New Chat":
        chat.title = text[:30] + "..." if len(text) > 30 else text
        session.add(chat)

    # 2. Save User Message
    user_msg = Message(chat_id=chat_id, role="user", content=text)
    session.add(user_msg)
    session.commit()
    
    # 3. Load conversation history for LLM context
    history_stmt = select(Message).where(Message.chat_id == chat_id).order_by(Message.created_at)
    history_msgs = session.exec(history_stmt).all()
    history = [{"role": m.role, "content": m.content} for m in history_msgs]
    
    # Build a config summary from panel values for LLM awareness
    config_summary = None
    if custom_config:
        config_summary = {
            "sl_mult": custom_config.get("sl_mult"),
            "tp_mult": custom_config.get("tp_mult"),
            "max_bars": custom_config.get("max_bars"),
            "symbol": custom_config.get("symbol"),
            "timeframe": custom_config.get("timeframe"),
        }
    
    # 4. Call LLM with history + config context
    intent = await parse_user_intent(text, history=history, current_config=config_summary)
    
    strategy_id = None
    
    # 4. Handle Strategy Execution
    if intent.action == "RUN_STRATEGY" and intent.config:
        # Merge LLM config with panel config intelligently
        if custom_config:
            config = _merge_configs(intent.config, custom_config)
        else:
            config = intent.config
        
        try:
            global_cfg = config.get("resources", {}).get("global_config", {}).get("config", {})
            symbol = global_cfg.get("symbol", "Unknown")
            timeframe = global_cfg.get("timeframe", "Unknown")
            
            # Create Strategy Record
            strat = Strategy(
                name=f"{symbol} {timeframe}",
                symbol=symbol,
                timeframe=timeframe,
                user_id=chat.user_id,
                chat_id=chat_id,
                pipeline_run_id=str(uuid.uuid4())[:8],
                config_json=json.dumps(config),
                status="RUNNING"
            )
            session.add(strat)
            session.commit()
            strategy_id = strat.id
            
            status_msg = _start_pipeline(strategy_id, config, strat, session)
            intent.message += status_msg
            
        except Exception as e:
            intent.message += f"\n\n**Error starting pipeline:** {str(e)}"

    elif intent.action == "REPEAT":
        # Look up the most recent strategy in this chat and re-run with its config
        last_strat = session.exec(
            select(Strategy)
            .where(Strategy.chat_id == chat_id)
            .order_by(desc(Strategy.created_at))
        ).first()

        if last_strat and last_strat.config_json:
            config = json.loads(last_strat.config_json)
            # Merge with panel config if provided
            if custom_config:
                config = _merge_configs(config, custom_config)
            try:
                global_cfg = config.get("resources", {}).get("global_config", {}).get("config", {})
                symbol = global_cfg.get("symbol", "Unknown")
                timeframe = global_cfg.get("timeframe", "Unknown")

                strat = Strategy(
                    name=f"{symbol} {timeframe}",
                    symbol=symbol,
                    timeframe=timeframe,
                    user_id=chat.user_id,
                    chat_id=chat_id,
                    pipeline_run_id=str(uuid.uuid4())[:8],
                    config_json=json.dumps(config),
                    status="RUNNING"
                )
                session.add(strat)
                session.commit()
                strategy_id = strat.id

                status_msg = _start_pipeline(strategy_id, config, strat, session)
                intent.message += status_msg
            except Exception as e:
                intent.message += f"\n\n**Error re-running pipeline:** {str(e)}"
        else:
            intent.message = "No previous run found in this chat to repeat. Start a new run first."

    elif intent.action == "PROPOSE_CONFIG":
        # Store the proposed overrides in config_json so CONFIRM can pick them up
        # The LLM message already explains the proposed change
        # intent.config holds the overrides dict from the LLM
        proposal = {"__proposal__": True, "overrides": intent.config or {}}
        intent.config = proposal

    elif intent.action == "CONFIRM":
        # Find the last assistant message with a __proposal__ in this chat
        proposal_msgs = session.exec(
            select(Message)
            .where(Message.chat_id == chat_id, Message.role == "assistant", Message.config_json.isnot(None))
            .order_by(desc(Message.created_at))
        ).all()
        
        proposal_found = None
        for pm in proposal_msgs:
            try:
                cfg_data = json.loads(pm.config_json)
                if cfg_data.get("__proposal__"):
                    proposal_found = cfg_data
                    break
            except (json.JSONDecodeError, TypeError):
                continue
        
        if proposal_found:
            overrides = proposal_found.get("overrides", {})
            # Build config from panel + apply the proposed overrides
            base_config = custom_config or {}
            # Merge overrides into panel config
            for key, val in overrides.items():
                if val is not None:
                    base_config[key] = val
            
            config = _build_full_config(base_config)
            
            try:
                global_cfg = config.get("resources", {}).get("global_config", {}).get("config", {})
                symbol = global_cfg.get("symbol", "Unknown")
                timeframe = global_cfg.get("timeframe", "Unknown")
                
                strat = Strategy(
                    name=f"{symbol} {timeframe}",
                    symbol=symbol,
                    timeframe=timeframe,
                    user_id=chat.user_id,
                    chat_id=chat_id,
                    pipeline_run_id=str(uuid.uuid4())[:8],
                    config_json=json.dumps(config),
                    status="RUNNING"
                )
                session.add(strat)
                session.commit()
                strategy_id = strat.id
                
                status_msg = _start_pipeline(strategy_id, config, strat, session)
                intent.message += status_msg
            except Exception as e:
                intent.message += f"\n\n**Error starting pipeline:** {str(e)}"
        else:
            intent.message = "No pending proposal found. Try suggesting a change first (e.g., 'what if SL is 2?')."

    # 5. Save Assistant Message
    ai_msg = Message(
        chat_id=chat_id, 
        role="assistant", 
        content=intent.message,
        config_json=json.dumps(intent.config) if intent.config else None
    )
    session.add(ai_msg)
    session.commit()
    
    return {
        "message_id": ai_msg.id,
        "role": "assistant",
        "content": ai_msg.content,
        "strategy_id": strategy_id,
        "action": intent.action
    }


@router.post("/{chat_id}/run")
async def run_experiment(
    chat_id: int,
    config: dict = Body(...),
    session: Session = Depends(get_session)
):
    """
    Trigger pipeline directly from config panel (no LLM).
    Called by 'Run Experiment' button.
    """
    chat = session.get(Chat, chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Build full pipeline config from panel values
    full_config = _build_full_config(config)
    
    global_cfg = full_config.get("resources", {}).get("global_config", {}).get("config", {})
    symbol = global_cfg.get("symbol", "Unknown")
    timeframe = global_cfg.get("timeframe", "Unknown")
    
    # Save user action as a message
    user_msg = Message(
        chat_id=chat_id,
        role="user",
        content=f"Run experiment: {symbol} {timeframe}"
    )
    session.add(user_msg)
    
    # Update chat title if still default
    if chat.title == "New Chat":
        chat.title = f"{symbol} {timeframe}"
        session.add(chat)
    
    # Create Strategy Record
    strat = Strategy(
        name=f"{symbol} {timeframe}",
        symbol=symbol,
        timeframe=timeframe,
        user_id=chat.user_id,
        chat_id=chat_id,
        pipeline_run_id=str(uuid.uuid4())[:8],
        config_json=json.dumps(full_config),
        status="RUNNING"
    )
    session.add(strat)
    session.commit()
    
    strategy_id = strat.id

    # Save assistant response
    status_msg = _start_pipeline(strategy_id, full_config, strat, session)
    ai_msg = Message(
        chat_id=chat_id,
        role="assistant",
        content=status_msg.strip(),
        config_json=json.dumps(full_config)
    )
    session.add(ai_msg)
    session.commit()
    
    return {
        "message_id": ai_msg.id,
        "role": "assistant",
        "content": ai_msg.content,
        "strategy_id": strategy_id,
        "action": "RUN_STRATEGY"
    }