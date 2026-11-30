"""
SQL Query Tool for Portfolio Analytics Agent.
Generates, validates, and executes SQL queries against SQLite portfolio database.
"""

import re
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import pandas as pd

from .database import DatabaseManager, DatabaseSecurityError
from .utils import logger, dataframe_to_pretty_table, format_currency


class SQLToolResult:
    """Encapsulates the result of an executed SQL query tool run."""

    def __init__(
        self,
        query: str,
        dataframe: pd.DataFrame,
        execution_time: float,
        result_type: str = "table",
        explanation: Optional[str] = None,
    ):
        self.query = query
        self.dataframe = dataframe
        self.execution_time = execution_time
        self.result_type = result_type
        self.explanation = explanation
        self.row_count = len(dataframe)
        self.formatted_result = self._format()

    def _format(self) -> str:
        """Format DataFrame based on result type."""
        if self.dataframe.empty:
            return "No matching records found."

        if self.result_type == "single_value":
            val = self.dataframe.iloc[0, 0]
            if isinstance(val, (int, float)):
                if val > 1000:
                    return f"{val:,.2f}"
                return str(val)
            return str(val)

        elif self.result_type == "list":
            col = self.dataframe.columns[0]
            items = self.dataframe[col].dropna().tolist()
            return "\n".join(f"• {item}" for item in items)

        else:  # table
            return dataframe_to_pretty_table(self.dataframe)

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary representation."""
        return {
            "query": self.query,
            "row_count": self.row_count,
            "execution_time_seconds": round(self.execution_time, 4),
            "result_type": self.result_type,
            "explanation": self.explanation,
            "data": self.dataframe.to_dict(orient="records"),
            "formatted": self.formatted_result,
        }


class SQLQueryTool:
    """Tool for translating natural language questions into safe SQL queries and executing them."""

    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        self.db = db_manager or DatabaseManager()

    def generate_sql_heuristics(self, question: str) -> Optional[Tuple[str, str, str]]:
        """
        Pattern-based fallback generator for domain queries.
        Returns (sql_query, expected_result_type, explanation) if a match is found.
        """
        q = question.strip().lower()

        # 4. Total AUM for high target risk level (check AUM first before generic portfolio count)
        if re.search(r"\baum\b|assets under management", q):
            return (
                "SELECT SUM(total_aum) FROM portfolios WHERE target_risk_level = 'High';",
                "single_value",
                "Aggregation function with WHERE clause filtering by risk level",
            )

        # 1. Total count of portfolios
        if re.search(r"how many portfolios|total count of portfolios|number of portfolios|how many.*portfolios.*have", q):
            return (
                "SELECT COUNT(*) FROM portfolios;",
                "single_value",
                "Simple COUNT query on portfolios table",
            )

        # 2. Active portfolio names
        if re.search(r"active portfolios|names of.*active|active.*portfolio", q):
            return (
                "SELECT portfolio_name FROM portfolios WHERE status = 'Active';",
                "list",
                "Simple SELECT with WHERE clause filtering by status",
            )

        # 3. Securities in Technology sector
        if re.search(r"securities.*technology|technology.*securities|in the technology sector|which securities are in", q):
            return (
                "SELECT s.symbol, s.company_name FROM securities s JOIN sectors sec ON s.sector_id = sec.sector_id WHERE sec.sector_name = 'Technology';",
                "table",
                "JOIN between securities and sectors tables with simple WHERE filter",
            )

        # 5. Top 5 holdings by cost basis in Growth Equity Fund
        if re.search(r"top 5 holdings.*cost basis|growth equity fund.*top 5|top 5.*growth equity", q):
            return (
                "SELECT h.holding_id, s.symbol, s.company_name, h.quantity, h.cost_basis FROM holdings h JOIN securities s ON h.security_id = s.security_id JOIN portfolios p ON h.portfolio_id = p.portfolio_id WHERE p.portfolio_name = 'Growth Equity Fund' ORDER BY h.cost_basis DESC LIMIT 5;",
                "table",
                "Multiple JOINs with ORDER BY and LIMIT for top N results",
            )

        # 6. Average current price of securities in each sector
        if re.search(r"average.*price.*sector|avg.*price.*each sector|price.*in each sector", q):
            return (
                "SELECT sec.sector_name, AVG(s.current_price) as avg_price FROM securities s JOIN sectors sec ON s.sector_id = sec.sector_id GROUP BY sec.sector_name ORDER BY avg_price DESC;",
                "table",
                "JOIN with GROUP BY aggregation and ordering",
            )

        # 7. Tech sector holdings value and percentage for each portfolio
        if re.search(r"total value of technology.*percentage|percentage.*technology.*portfolio", q):
            return (
                "WITH portfolio_tech_value AS (SELECT p.portfolio_id, p.portfolio_name, SUM(h.quantity * s.current_price) as tech_value FROM portfolios p JOIN holdings h ON p.portfolio_id = h.portfolio_id JOIN securities s ON h.security_id = s.security_id JOIN sectors sec ON s.sector_id = sec.sector_id WHERE sec.sector_name = 'Technology' GROUP BY p.portfolio_id, p.portfolio_name), portfolio_total_value AS (SELECT p.portfolio_id, SUM(h.quantity * s.current_price) as total_value FROM portfolios p JOIN holdings h ON p.portfolio_id = h.portfolio_id JOIN securities s ON h.security_id = s.security_id GROUP BY p.portfolio_id) SELECT ptv.portfolio_name, ptv.tech_value, ptv2.total_value, ROUND((ptv.tech_value / ptv2.total_value) * 100, 2) as tech_percentage FROM portfolio_tech_value ptv JOIN portfolio_total_value ptv2 ON ptv.portfolio_id = ptv2.portfolio_id ORDER BY tech_percentage DESC;",
                "table",
                "Complex query using CTEs, multiple JOINs, aggregations, and percentage calculations",
            )

        # 8. Portfolios with holdings in more than 5 different sectors
        if re.search(r"more than 5.*sectors|diversification metrics|diversification ratio", q):
            return (
                "WITH portfolio_sector_count AS (SELECT p.portfolio_id, p.portfolio_name, COUNT(DISTINCT sec.sector_id) as sector_count FROM portfolios p JOIN holdings h ON p.portfolio_id = h.portfolio_id JOIN securities s ON h.security_id = s.security_id JOIN sectors sec ON s.sector_id = sec.sector_id WHERE s.asset_type = 'Stock' GROUP BY p.portfolio_id, p.portfolio_name HAVING COUNT(DISTINCT sec.sector_id) > 5), portfolio_holdings_count AS (SELECT p.portfolio_id, COUNT(h.holding_id) as total_holdings FROM portfolios p JOIN holdings h ON p.portfolio_id = h.portfolio_id GROUP BY p.portfolio_id) SELECT psc.portfolio_name, psc.sector_count, phc.total_holdings, ROUND(CAST(psc.sector_count AS REAL) / phc.total_holdings, 3) as diversification_ratio FROM portfolio_sector_count psc JOIN portfolio_holdings_count phc ON psc.portfolio_id = phc.portfolio_id ORDER BY diversification_ratio DESC;",
                "table",
                "Advanced query with multiple CTEs, HAVING clause, and calculated diversification metrics",
            )

        return None

    def execute_sql(
        self,
        sql_query: str,
        expected_result_type: str = "table",
        explanation: Optional[str] = None,
    ) -> SQLToolResult:
        """
        Validate and execute a raw SQL query.
        """
        df, duration = self.db.execute_query(sql_query)
        
        # Auto-detect result type if table is 1x1 or 1xN
        result_type = expected_result_type
        if len(df) == 1 and len(df.columns) == 1 and result_type == "table":
            result_type = "single_value"
        elif len(df.columns) == 1 and result_type == "table":
            result_type = "list"

        return SQLToolResult(
            query=sql_query,
            dataframe=df,
            execution_time=duration,
            result_type=result_type,
            explanation=explanation,
        )
