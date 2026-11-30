"""
Database Manager for Portfolio Analytics Agent.
Handles SQLite database lifecycle, CSV data loading, schema inspection, and safe query execution.
"""

import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from .config import (
    DATABASE_PATH,
    SCHEMA_PATH,
    DATA_DIR,
    FORBIDDEN_SQL_PATTERNS,
)
from .utils import logger


class DatabaseSecurityError(Exception):
    """Raised when a query violates SQL safety rules."""
    pass


class DatabaseManager:
    """Manages SQLite database connections, schema setup, data ingestion, and safe execution."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DATABASE_PATH
        self._ensure_db_initialized()

    def _ensure_db_initialized(self) -> None:
        """Initialize database with schema and data if not already existing."""
        if not os.path.exists(self.db_path) or os.path.getsize(self.db_path) == 0:
            logger.info(f"Database not found at {self.db_path}. Initializing...")
            self.init_db()
            self.load_data()

    def get_connection(self) -> sqlite3.Connection:
        """Create and return a configured connection to the SQLite database."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        # Enable foreign keys
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_db(self, schema_file: Optional[str] = None) -> None:
        """Execute the SQL schema file to create tables and indices."""
        schema_path = schema_file or SCHEMA_PATH
        if not os.path.exists(schema_path):
            raise FileNotFoundError(f"Schema file not found at {schema_path}")

        logger.info(f"Creating database schema from {schema_path}...")
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()

        with self.get_connection() as conn:
            conn.executescript(schema_sql)
            conn.commit()
        logger.info("Database schema initialized successfully.")

    def load_data(self, data_directory: Optional[str] = None) -> Dict[str, int]:
        """
        Load all CSV files from data directory into SQLite database.
        Returns a dict of {table_name: rows_loaded}.
        """
        data_dir = Path(data_directory or DATA_DIR)
        if not data_dir.exists():
            raise FileNotFoundError(f"Data directory not found at {data_dir}")

        # Loading order respecting foreign keys
        tables = [
            "sectors",
            "securities",
            "benchmarks",
            "portfolios",
            "holdings",
            "transactions",
            "historical_prices",
            "portfolio_performance",
            "risk_metrics",
        ]

        loaded_counts: Dict[str, int] = {}

        with self.get_connection() as conn:
            # Temporarily disable foreign keys during bulk reload cleanup
            conn.execute("PRAGMA foreign_keys = OFF;")
            for table in reversed(tables):
                conn.execute(f"DELETE FROM {table};")

            for table in tables:
                csv_path = data_dir / f"{table}.csv"
                if not csv_path.exists():
                    logger.warning(f"File {csv_path} does not exist, skipping table '{table}'.")
                    continue

                df = pd.read_csv(csv_path)
                
                # Replace empty strings or whitespace with None for nullable columns
                df = df.map(lambda x: None if (isinstance(x, str) and x.strip() == "") else x)
                
                # Load dataframe into table
                df.to_sql(table, conn, if_exists="append", index=False)
                loaded_counts[table] = len(df)
                logger.info(f"Loaded {len(df)} rows into table '{table}'.")

            conn.commit()
            conn.execute("PRAGMA foreign_keys = ON;")

        logger.info("All data files loaded successfully.")
        return loaded_counts

    def validate_query_safety(self, sql_query: str) -> None:
        """
        Validate that the query is strictly read-only and free of destructive statements.
        Raises DatabaseSecurityError if violations are found.
        """
        cleaned = sql_query.strip()
        
        # Check if query starts with SELECT or WITH (read-only allowed)
        if not (cleaned.upper().startswith("SELECT") or cleaned.upper().startswith("WITH")):
            raise DatabaseSecurityError(
                f"Security violation: Query must be a read-only SELECT or WITH statement. Got: {cleaned[:30]}..."
            )

        # Check for forbidden SQL keywords and injection patterns
        for pattern in FORBIDDEN_SQL_PATTERNS:
            if re.search(pattern, cleaned, re.IGNORECASE):
                raise DatabaseSecurityError(
                    f"Security violation: Prohibited SQL pattern detected ('{pattern}') in query: {cleaned}"
                )

        # Prohibit multiple SQL statements in a single execution
        statements = [s for s in cleaned.split(";") if s.strip()]
        if len(statements) > 1:
            raise DatabaseSecurityError(
                "Security violation: Multiple statements separated by semicolon are not allowed."
            )

    def execute_query(
        self, sql_query: str, params: Optional[Tuple[Any, ...]] = None
    ) -> Tuple[pd.DataFrame, float]:
        """
        Safely execute a read-only SQL query and return (results_dataframe, execution_duration_seconds).
        """
        # Strip trailing semicolon if present
        clean_sql = sql_query.strip().rstrip(";")
        
        # Validate query safety
        self.validate_query_safety(clean_sql)

        start_time = time.perf_counter()
        with self.get_connection() as conn:
            try:
                if params:
                    df = pd.read_sql_query(clean_sql, conn, params=params)
                else:
                    df = pd.read_sql_query(clean_sql, conn)
            except Exception as e:
                logger.error(f"SQL execution error for query: {clean_sql} -> {e}")
                raise

        duration = time.perf_counter() - start_time
        return df, duration

    def get_table_names(self) -> List[str]:
        """Get list of user tables in the database."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            )
            return [row["name"] for row in cursor.fetchall()]

    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """Get column info for a specific table."""
        with self.get_connection() as conn:
            cursor = conn.execute(f"PRAGMA table_info({table_name});")
            return [
                {
                    "cid": row["cid"],
                    "name": row["name"],
                    "type": row["type"],
                    "notnull": bool(row["notnull"]),
                    "dflt_value": row["dflt_value"],
                    "pk": bool(row["pk"]),
                }
                for row in cursor.fetchall()
            ]

    def get_schema_summary(self) -> str:
        """Generate a concise string summary of all tables and columns for LLM prompts."""
        tables = self.get_table_names()
        schema_lines = []
        for table in tables:
            cols = self.get_table_schema(table)
            col_strs = [f"{c['name']} ({c['type']}{' PK' if c['pk'] else ''})" for c in cols]
            schema_lines.append(f"Table: {table}\n  Columns: {', '.join(col_strs)}")
        return "\n\n".join(schema_lines)

    def get_all_portfolios(self) -> List[Dict[str, Any]]:
        """Fetch all portfolios with id, name, risk, and AUM."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT portfolio_id, portfolio_name, target_risk_level, total_aum, strategy_type, status FROM portfolios ORDER BY portfolio_id;"
            )
            return [dict(row) for row in cursor.fetchall()]
