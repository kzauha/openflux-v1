"""
Utility functions for timeframe handling and data conversion.
"""

import numpy as np

# Valid exchange timeframes in hours for snapping
VALID_TIMEFRAMES_MAP = {
    '1m': 1/60, '3m': 3/60, '5m': 5/60, '15m': 15/60, '30m': 30/60,
    '1h': 1, '2h': 2, '4h': 4, '6h': 6, '8h': 8, '12h': 12,
    '1d': 24, '3d': 72, '1w': 168
}


def snap_to_valid_timeframe(timeframe: str) -> str:
    """
    Snaps any timeframe to the nearest valid exchange timeframe.
    Example: '20h' -> '1d', '7h' -> '8h', '45m' -> '1h'
    """
    try:
        input_hours = timeframe_to_hours(timeframe)
    except ValueError:
        return '4h'  # Default fallback
    
    # Find closest valid timeframe
    closest_tf = min(
        VALID_TIMEFRAMES_MAP.keys(),
        key=lambda tf: abs(VALID_TIMEFRAMES_MAP[tf] - input_hours)
    )
    return closest_tf


def timeframe_to_hours(timeframe: str) -> float:
    """
    Converts a timeframe string (e.g., '4h', '1d', '15m') to hours.
    Supports: m (minutes), h (hours), d (days), w (weeks)
    """
    tf = timeframe.lower().strip()
    
    if tf.endswith('m'):
        return int(tf[:-1]) / 60
    elif tf.endswith('h'):
        return int(tf[:-1])
    elif tf.endswith('d'):
        return int(tf[:-1]) * 24
    elif tf.endswith('w'):
        return int(tf[:-1]) * 24 * 7
    else:
        raise ValueError(f"Unknown timeframe format: {timeframe}")


def days_to_bars(days: int, timeframe: str) -> int:
    """
    Converts a number of days to the equivalent bar count for a given timeframe.
    Example: days_to_bars(12, '4h') = 72 bars (12 days * 24h / 4h)
    """
    hours_per_bar = timeframe_to_hours(timeframe)
    return int((days * 24) / hours_per_bar)


def to_native(value):
    """
    Convert numpy/pandas scalar types to native Python types.
    Recursively handles dicts, lists, tuples, and numpy arrays.
    """
    if isinstance(value, dict):
        return {k: to_native(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_native(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    return value
