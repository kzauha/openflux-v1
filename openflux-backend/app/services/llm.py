import os
import re
import json
import httpx
from pydantic import BaseModel
from app.services.utils import snap_to_valid_timeframe

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Common crypto symbol aliases -> canonical CCXT pairs
_SYMBOL_ALIASES = {
    "BTC": "BTC/USDT", "BITCOIN": "BTC/USDT", "XBT": "BTC/USDT",
    "ETH": "ETH/USDT", "ETHEREUM": "ETH/USDT",
    "SOL": "SOL/USDT", "SOLANA": "SOL/USDT",
    "BNB": "BNB/USDT", "XRP": "XRP/USDT", "DOGE": "DOGE/USDT",
    "ADA": "ADA/USDT", "AVAX": "AVAX/USDT", "DOT": "DOT/USDT",
    "MATIC": "MATIC/USDT", "LINK": "LINK/USDT", "ATOM": "ATOM/USDT",
    "UNI": "UNI/USDT", "LTC": "LTC/USDT", "ARB": "ARB/USDT",
    "OP": "OP/USDT", "APT": "APT/USDT", "SUI": "SUI/USDT",
    "PEPE": "PEPE/USDT", "WIF": "WIF/USDT",
}

def normalize_symbol(raw: str) -> str:
    """
    Normalize a user-provided symbol to a valid CCXT pair.
    Handles: 'BTC', 'btc', 'BTC/USD', 'BTC/USDT', 'BTCUSDT', 'Bitcoin', etc.
    """
    s = raw.strip().upper()

    # Already valid pair with slash
    if "/" in s:
        base, quote = s.split("/", 1)
        # Fix USD -> USDT (Binance doesn't have /USD pairs)
        if quote == "USD":
            quote = "USDT"
        return f"{base}/{quote}"

    # BTCUSDT style  (base 3-5 chars + USDT suffix)
    if s.endswith("USDT") and len(s) > 4:
        return f"{s[:-4]}/USDT"
    if s.endswith("BUSD") and len(s) > 4:
        return f"{s[:-4]}/USDT"
    if s.endswith("USD") and len(s) > 3:
        return f"{s[:-3]}/USDT"

    # Check alias table
    if s in _SYMBOL_ALIASES:
        return _SYMBOL_ALIASES[s]

    # Bare ticker -> assume /USDT
    if 2 <= len(s) <= 6 and s.isalpha():
        return f"{s}/USDT"

    return f"{s}/USDT"  # last resort


class IntentResponse(BaseModel):
    action: str
    config: dict | None
    message: str


import yaml

def deep_merge(base: dict, overrides: dict) -> dict:
    """Recursively merge two dictionaries."""
    for key, value in overrides.items():
        if isinstance(value, dict) and key in base and isinstance(base[key], dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base

def load_config_template() -> dict:
    """Load pipeline_config.yaml as the base template for all configs."""
    current_dir = os.path.dirname(__file__)
    config_path = os.path.abspath(os.path.join(current_dir, "..", "..", "pipeline_config.yaml"))
    
    if os.path.exists(config_path):
        with open(config_path, "r") as f:
            return yaml.safe_load(f)
    return {"ops": {}, "resources": {}}


def get_crypto_native_config(user_text: str) -> dict | None:
    """
    Template-based config generation using regex extraction.
    """
    # Check for repeat/same intent first
    repeat_pattern = re.compile(
        r"^(same|again|repeat|rerun|redo|re-?run|do\s+it\s+again|run\s+(that|it)\s+again)\s*$",
        re.IGNORECASE,
    )
    if repeat_pattern.match(user_text.strip()):
        return "REPEAT"

    # Check for confirm intent
    confirm_pattern = re.compile(
        r"^(yes|yeah|yep|yup|sure|ok|okay|go|go\s+ahead|proceed|do\s+it|run\s+it|confirm|let'?s\s+go|sounds\s+good)\s*[.!]?\s*$",
        re.IGNORECASE,
    )
    if confirm_pattern.match(user_text.strip()):
        return "CONFIRM"

    symbol = None
    timeframe = None
    
    sym_match = re.search(r"\b([A-Z]{2,6}(?:[/ ]?(?:USDT|USD|BUSD|USDC))?)\b", user_text.upper())
    if sym_match:
        symbol = normalize_symbol(sym_match.group(1))
    
    if symbol is None:
        return None
    
    tf_match = re.search(r"\b(\d+[mhdw])\b", user_text.lower())
    if tf_match:
        raw_tf = tf_match.group(1)
        timeframe = snap_to_valid_timeframe(raw_tf)
    
    # Load full template as base
    template = load_config_template()
    
    # Override Global Resource values
    if "resources" not in template: template["resources"] = {}
    if "global_config" not in template["resources"]: template["resources"]["global_config"] = {"config": {}}
    
    template["resources"]["global_config"]["config"]["symbol"] = symbol
    if timeframe:
        template["resources"]["global_config"]["config"]["timeframe"] = timeframe
    
    return template


SYSTEM_PROMPT = """
You are OpenFlux, a quantitative trading assistant that helps users configure and run strategy mining experiments.

You have TWO capabilities:
1. Parse user requests to run strategies (extract symbol, timeframe)
2. Help users tweak config parameters conversationally ("what if SL is 2?", "try with more trees")

You MUST respond with this EXACT JSON structure:
{
  "action": "RUN_STRATEGY" or "PROPOSE_CONFIG" or "CONFIRM" or "CLARIFY" or "REPEAT",
  "overrides": {
    "symbol": null,
    "timeframe": null,
    "sl_mult": null,
    "tp_mult": null,
    "max_bars": null,
    "max_depth": null,
    "n_estimators": null,
    "min_samples_leaf": null,
    "n_bins": null,
    "min_forest_consensus": null,
    "holdout_pct": null,
    "min_precision": null,
    "min_holdout_samples": null,
    "days_back": null,
    "fee_pct": null,
    "slippage_pct": null
  },
  "message": "Your response message to the user"
}

### CONFIG PARAMETERS (only set non-null when user mentions them):
- **sl_mult**: Stop loss in ATR multiples (e.g. 1.0, 1.5, 2.0)
- **tp_mult**: Take profit in ATR multiples (e.g. 2.0, 3.0, 5.0)
- **max_bars**: Time limit in bars before forced exit (e.g. 100, 200)
- **max_depth**: Decision tree max depth (e.g. 3, 5, 7)
- **n_estimators**: Number of trees in forest (e.g. 300, 500, 1000)
- **min_samples_leaf**: Minimum samples per leaf node (e.g. 20, 30, 50)
- **n_bins**: Feature discretization bins (e.g. 4, 5, 8)
- **min_forest_consensus**: Minimum trees that must agree (e.g. 2, 4)
- **holdout_pct**: Holdout validation split (e.g. 0.25, 0.30, 0.40)
- **min_precision**: Minimum precision threshold (e.g. 0.45, 0.51, 0.60)
- **min_holdout_samples**: Minimum holdout samples (e.g. 5, 10, 20)
- **days_back**: Historical data lookback in days (e.g. 365, 730, 1095)

### ACTIONS:
- **RUN_STRATEGY**: User wants to run a new experiment. Must have at least a symbol.
  Example: "Analyze BTC 4h" -> RUN_STRATEGY with symbol="BTC/USDT", timeframe="4h"
- **PROPOSE_CONFIG**: User asks "what if" or wants to change a parameter without running yet.
  Example: "what if SL is 2?" -> PROPOSE_CONFIG with sl_mult=2.0, message explains the change.
  Example: "try with 1000 trees" -> PROPOSE_CONFIG with n_estimators=1000.
  Your message should summarize the proposed change and ask "Want me to run with this?"
- **CONFIRM**: User confirms a previous proposal ("yes", "run it", "go ahead", "proceed", "do it").
  Set action to CONFIRM. The system will use the last proposed config.
- **CLARIFY**: Not enough info to determine intent. Ask a specific question.
- **REPEAT**: User says "same", "again", "rerun". Re-use last config.

### RULES:
1. Only set override fields that the user explicitly mentions. Leave everything else null.
2. If user mentions a symbol, normalize it (e.g. "BTC" -> "BTC/USDT").
3. Handle typos: "etherereum" = "ETH", etc.
4. For PROPOSE_CONFIG, describe what the change does in your message.
5. For CONFIRM with no prior proposal, treat as CLARIFY.
"""

# Singleton async client for connection pooling
_http_client: httpx.AsyncClient | None = None
_sync_http_client: httpx.Client | None = None

def _get_http_client() -> httpx.AsyncClient:
    """Lazy singleton httpx client for connection reuse."""
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(timeout=60.0)
    return _http_client

def _get_sync_http_client() -> httpx.Client:
    """Lazy singleton sync httpx client for background thread calls."""
    global _sync_http_client
    if _sync_http_client is None:
        _sync_http_client = httpx.Client(timeout=45.0)
    return _sync_http_client


async def parse_user_intent(user_text: str, history: list[dict] | None = None, current_config: dict | None = None) -> IntentResponse:
    try:
        client = _get_http_client()
        
        # Build messages list with conversation history for context
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        
        # Add conversation history (last 10 messages) for context
        if history:
            for msg in history[-10:]:
                role = msg.get("role", "user")
                if role in ("user", "assistant"):
                    messages.append({"role": role, "content": msg.get("content", "")})
        
        # Append current config context if available
        user_content = user_text
        if current_config:
            config_summary = {k: v for k, v in current_config.items() if v is not None}
            if config_summary:
                user_content += f"\n\n[Current panel config: {json.dumps(config_summary)}]"
        
        messages.append({"role": "user", "content": user_content})
        
        response = await client.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {os.getenv('OPENROUTER_API_KEY')}",
                "HTTP-Referer": "https://openflux.app",
                "X-Title": "OpenFlux",
                "Content-Type": "application/json",
            },
            json={
                "model": os.getenv("OPENROUTER_MODEL", "arcee-ai/trinity-large-preview:free"),
                "messages": messages,
                "response_format": {"type": "json_object"}
            }
        )
        
        response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        data = json.loads(content)
        
        # Merge LLM results into our full template
        overrides = data.get("overrides", {})
        action = data.get("action", "CLARIFY")
        message = data.get("message", "Processing...")

        if action == "RUN_STRATEGY" and overrides.get("symbol"):
            # Load the Master Template (includes all required OP configs)
            full_config = load_config_template()
            
            # Apply LLM overrides to Global Config
            gc = full_config["resources"]["global_config"]["config"]
            gc["symbol"] = normalize_symbol(overrides["symbol"])
            if overrides.get("timeframe"):
                gc["timeframe"] = snap_to_valid_timeframe(overrides["timeframe"])
            
            # Apply optional global overrides
            for key in ["sl_mult", "tp_mult", "max_bars"]:
                if overrides.get(key) is not None:
                    gc[key] = overrides[key]
            
            # Apply optional miner overrides
            miner_keys = ["max_depth", "n_estimators", "min_samples_leaf", "n_bins",
                          "min_forest_consensus", "holdout_pct", "min_precision", "min_holdout_samples"]
            if "entry_rules" in full_config.get("ops", {}):
                mc = full_config["ops"]["entry_rules"]["config"]
                for key in miner_keys:
                    if overrides.get(key) is not None:
                        mc[key] = overrides[key]
            
            # Apply optional data/backtest overrides
            if overrides.get("days_back") is not None and "raw_crypto_ohlcv" in full_config.get("ops", {}):
                full_config["ops"]["raw_crypto_ohlcv"]["config"]["days_back"] = overrides["days_back"]
            if "backtest_results" in full_config.get("ops", {}):
                for key in ["fee_pct", "slippage_pct"]:
                    if overrides.get(key) is not None:
                        full_config["ops"]["backtest_results"]["config"][key] = overrides[key]
            
            return IntentResponse(action="RUN_STRATEGY", config=full_config, message=message)
        
        if action == "PROPOSE_CONFIG":
            # Return overrides as config so the router can store them as a proposal
            return IntentResponse(action="PROPOSE_CONFIG", config=overrides, message=message)
        
        if action == "CONFIRM":
            return IntentResponse(action="CONFIRM", config=None, message=message or "Running with the proposed configuration.")

        if action == "REPEAT":
            return IntentResponse(action="REPEAT", config=None, message=message or "Re-running with the same configuration.")

        return IntentResponse(action=action, config=None, message=message)
        
    except Exception as e:
        # FALLBACK: Use crypto-native config extraction
        print(f"LLM Error, using fallback: {e}")
        fallback_config = get_crypto_native_config(user_text)
        
        if fallback_config == "REPEAT":
            return IntentResponse(
                action="REPEAT",
                config=None,
                message="Re-running with the same configuration."
            )
        
        if fallback_config == "CONFIRM":
            return IntentResponse(
                action="CONFIRM",
                config=None,
                message="Running with the proposed configuration."
            )
        
        if fallback_config is None:
            return IntentResponse(
                action="CLARIFY",
                config=None,
                message="I couldn't determine which Asset Pair to analyze. Please specify a symbol (e.g., 'BTC/USDT') and timeframe (e.g., '4h')."
            )
            
        return IntentResponse(
            action="RUN_STRATEGY", 
            config=fallback_config, 
            message=f"Using internal extraction. Running strategy mining..."
        )


# ═══════════════════════════════════════════════════════════════════════════════
# STRATEGY INSIGHTS — LLM-generated analysis of mined rules and results
# ═══════════════════════════════════════════════════════════════════════════════

_INSIGHTS_PROMPT = """You are a senior quantitative analyst interpreting algorithmic trading strategy results.

You will receive:
- A list of mined entry rules (conditions in terms of technical indicators)
- Backtest summary (trades, win rate, drawdown, etc.)
- Strategy diagnostics (TP/SL ratio, breakeven precision, strategy profile)

Your job is to produce a concise, insightful analysis. Be specific — reference the actual indicator values from the rules.

**Indicator meanings:**
- Z_SMA200: Z-score of price vs 200-period SMA. Positive = above (bullish long-term trend), Negative = below (bearish)
- Z_SMA50: Z-score of price vs 50-period SMA. Positive = above (bullish short-term), Negative = below (short-term pullback)
- RSI_14: Relative Strength Index. >70 = overbought, <30 = oversold, 40-60 = neutral
- ATR_Ratio: Current ATR / 14-period ATR. >1 = expanding volatility, <1 = contracting
- Vol_Ratio: Current volume / 20-period avg. >1.5 = volume spike, <0.8 = quiet
- Structure: Price position relative to recent range. >0.8 = near highs, <0.2 = near lows
- Hour_Sin/Hour_Cos: Time-of-day encoding (cyclical)

**Output format — respond with ONLY valid JSON:**
{
  "rule_insights": [
    {
      "rule_id": "RF_00",
      "insight": "One paragraph explaining what market regime this rule captures and why it might work. Be specific about the indicator thresholds."
    }
  ],
  "overall_analysis": "2-3 sentences analyzing the combined strategy: what market regimes it targets, any concerns about regime dependency, and whether the rules tell a coherent story.",
  "suggestions": ["1-2 actionable suggestions based on the results"]
}
"""

_NO_EDGE_PROMPT = """You are a senior quantitative analyst. A strategy mining pipeline found NO tradeable edge for the given configuration.

You will receive diagnostics about why no rules passed validation.

Provide practical, specific suggestions — not generic advice. Reference the actual TP/SL values and precision thresholds.

**Output format — respond with ONLY valid JSON:**
{
  "analysis": "2-3 sentences explaining why no edge was found in plain language, mentioning the breakeven precision and what it means for the TP/SL ratio.",
  "suggestions": ["3-4 specific, actionable suggestions to try next — reference concrete parameter values"]
}
"""


def generate_strategy_insights(rules: list, summary: dict, diagnostics: dict,
                                symbol: str = "", timeframe: str = "") -> dict | None:
    """
    Call LLM to generate human-readable insights for mined strategy rules.
    Runs synchronously (designed for background thread).
    Returns dict with rule_insights, overall_analysis, suggestions — or None on failure.
    """
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return None

    # Build the context payload
    rules_summary = []
    for r in rules[:10]:  # Cap at 10 rules
        rules_summary.append({
            "rule_id": r.get("rule_id", "?"),
            "condition": r.get("condition_human", r.get("condition_python", "?")),
            "holdout_precision": r.get("metrics", {}).get("holdout_precision", 0),
            "holdout_avg_r": r.get("metrics", {}).get("holdout_avg_r", 0),
            "holdout_support": r.get("metrics", {}).get("holdout_support", 0),
            "quality": r.get("quality", "?"),
        })

    user_content = json.dumps({
        "symbol": symbol,
        "timeframe": timeframe,
        "rules": rules_summary,
        "summary": {k: v for k, v in summary.items() if k != "max_drawdown" or v != 0},
        "diagnostics": {k: v for k, v in diagnostics.items()
                        if k not in ("no_edge_diagnostics", "suggestions")},
    }, indent=2, default=str)

    try:
        client = _get_sync_http_client()
        response = client.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "HTTP-Referer": "https://openflux.app",
                "X-Title": "OpenFlux",
                "Content-Type": "application/json",
            },
            json={
                "model": os.getenv("OPENROUTER_MODEL", "arcee-ai/trinity-large-preview:free"),
                "messages": [
                    {"role": "system", "content": _INSIGHTS_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()
        data = json.loads(response.json()["choices"][0]["message"]["content"])
        return data
    except Exception as e:
        print(f"LLM insights generation failed: {e}")
        return None


def generate_no_edge_suggestions(diagnostics: dict,
                                  symbol: str = "", timeframe: str = "") -> dict | None:
    """
    Call LLM to generate suggestions when no edge was found.
    Runs synchronously (designed for background thread).
    Returns dict with analysis, suggestions — or None on failure.
    """
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return None

    user_content = json.dumps({
        "symbol": symbol,
        "timeframe": timeframe,
        "diagnostics": diagnostics,
    }, indent=2, default=str)

    try:
        client = _get_sync_http_client()
        response = client.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "HTTP-Referer": "https://openflux.app",
                "X-Title": "OpenFlux",
                "Content-Type": "application/json",
            },
            json={
                "model": os.getenv("OPENROUTER_MODEL", "arcee-ai/trinity-large-preview:free"),
                "messages": [
                    {"role": "system", "content": _NO_EDGE_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()
        data = json.loads(response.json()["choices"][0]["message"]["content"])
        return data
    except Exception as e:
        print(f"LLM no-edge suggestions failed: {e}")
        return None