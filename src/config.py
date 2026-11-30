"""
Configuration and settings management for Portfolio Analytics Agent.
"""

import os
import warnings
from pathlib import Path

# Suppress python version / SSL deprecation warnings
warnings.filterwarnings("ignore")

from dotenv import load_dotenv

# Base directory for the portfolio agent project
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env if present
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Configuration constants
DEFAULT_DB_PATH = str(BASE_DIR / "portfolio_database.db")
DATABASE_PATH = os.getenv("DATABASE_PATH", DEFAULT_DB_PATH)
SCHEMA_PATH = str(BASE_DIR / "database_schema.sql")
DATA_DIR = str(BASE_DIR / "data")
GROUND_TRUTH_PATH = str(BASE_DIR / "ground_truth_dataset.json")

# Gemini LLM configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Logging & Performance
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
ENABLE_CACHE = os.getenv("ENABLE_CACHE", "true").lower() in ("true", "1", "yes")

# Prohibited SQL keywords for SQL Injection & mutation prevention
FORBIDDEN_SQL_PATTERNS = [
    r"\bDROP\b",
    r"\bDELETE\b",
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bALTER\b",
    r"\bTRUNCATE\b",
    r"\bREPLACE\b",
    r"\bATTACH\b",
    r"\bDETACH\b",
    r"\bCREATE\b",
    r"\bPRAGMA\b",
    r"\bEXEC\b",
    r"\bEXECUTE\b",
    r";\s*--",
    r";\s*DROP",
    r";\s*DELETE",
]
