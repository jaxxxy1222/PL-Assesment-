"""
Utility functions for logging, terminal styling, and tabular formatting.
"""

import logging
import sys
from typing import Any, List, Dict
import pandas as pd

# Setup structured logger
logger = logging.getLogger("PortfolioAnalyticsAgent")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class Colors:
    """ANSI terminal colors."""
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"
    END = "\033[0m"


def colorize(text: str, color: str) -> str:
    """Format string with ANSI color code."""
    return f"{color}{text}{Colors.END}"


def format_currency(val: float) -> str:
    """Format numeric value as USD currency."""
    if val is None or pd.isna(val):
        return "N/A"
    return f"${val:,.2f}"


def format_percentage(val: float, decimals: int = 2) -> str:
    """Format float as percentage."""
    if val is None or pd.isna(val):
        return "N/A"
    return f"{val:.{decimals}f}%"


def generate_ascii_bar(percentage: float, max_width: int = 25) -> str:
    """Generate ASCII horizontal progress bar."""
    filled = int(round((percentage / 100.0) * max_width))
    filled = min(max_width, max(0, filled))
    empty = max_width - filled
    return f"[{'█' * filled}{'░' * empty}]"


def dataframe_to_pretty_table(df: pd.DataFrame, max_rows: int = 15) -> str:
    """Render DataFrame into a clean text table."""
    if df.empty:
        return "(No rows returned)"
    
    # Use pandas to format string
    pd.set_option('display.max_columns', 10)
    pd.set_option('display.width', 120)
    pd.set_option('display.float_format', lambda x: f'{x:,.2f}' if abs(x) >= 1 else f'{x:.4f}')
    
    if len(df) > max_rows:
        return df.head(max_rows).to_string(index=False) + f"\n... ({len(df) - max_rows} more rows)"
    return df.to_string(index=False)
