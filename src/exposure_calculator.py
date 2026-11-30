"""
Exposure Calculator Tool for Portfolio Analytics Agent.
Calculates sector exposures for a specified portfolio by combining holding weights
with security sector classifications, strictly excluding bond holdings.
"""

from typing import Any, Dict, List, Optional, Union
import pandas as pd

from .database import DatabaseManager
from .utils import logger, format_currency, format_percentage, generate_ascii_bar


class ExposureCalculatorTool:
    """Tool to calculate sector exposures for equities within a portfolio."""

    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        self.db = db_manager or DatabaseManager()

    def resolve_portfolio(self, identifier: Union[str, int]) -> Dict[str, Any]:
        """
        Resolve a portfolio by ID or Name (supports exact, case-insensitive, and partial match).
        Returns a dict with portfolio details or raises ValueError.
        """
        all_portfolios = self.db.get_all_portfolios()
        if not all_portfolios:
            raise ValueError("No portfolios found in database.")

        # 1. Match by numeric ID
        if isinstance(identifier, int) or (isinstance(identifier, str) and identifier.strip().isdigit()):
            pid = int(identifier)
            for p in all_portfolios:
                if p["portfolio_id"] == pid:
                    return p
            raise ValueError(f"Portfolio ID {pid} not found. Available IDs: {[p['portfolio_id'] for p in all_portfolios]}")

        # 2. Match by exact name (case-insensitive)
        clean_name = str(identifier).strip().lower()
        for p in all_portfolios:
            if p["portfolio_name"].strip().lower() == clean_name:
                return p

        # 3. Match by partial / substring / keyword match
        # Handle cases like 'international equity' -> 'International Equity Fund'
        # 'tech innovation' -> 'Tech Innovation Fund'
        matching = []
        for p in all_portfolios:
            p_name = p["portfolio_name"].lower()
            if clean_name in p_name or all(word in p_name for word in clean_name.split() if len(word) > 2):
                matching.append(p)

        if len(matching) == 1:
            return matching[0]
        elif len(matching) > 1:
            # Pick highest score or first match
            logger.info(f"Multiple matches for '{identifier}': {[p['portfolio_name'] for p in matching]}. Choosing '{matching[0]['portfolio_name']}'.")
            return matching[0]

        # 4. Keyword tokens match
        tokens = [t for t in clean_name.split() if t not in ("fund", "portfolio", "for", "the", "in", "of")]
        for p in all_portfolios:
            p_name = p["portfolio_name"].lower()
            if any(t in p_name for t in tokens):
                return p

        available_names = [p["portfolio_name"] for p in all_portfolios]
        raise ValueError(
            f"Could not find portfolio matching '{identifier}'. Available portfolios: {available_names}"
        )

    def calculate_exposure(
        self, portfolio_identifier: Union[str, int]
    ) -> Dict[str, Any]:
        """
        Calculate sector exposure breakdown for equity holdings in the specified portfolio.
        Bonds are ignored.
        """
        portfolio = self.resolve_portfolio(portfolio_identifier)
        pid = portfolio["portfolio_id"]
        pname = portfolio["portfolio_name"]

        # Check total holdings and bond holdings for context
        all_holdings_query = """
        SELECT h.holding_id, s.symbol, s.company_name, s.asset_type, h.current_weight
        FROM holdings h
        JOIN securities s ON h.security_id = s.security_id
        WHERE h.portfolio_id = ?;
        """
        df_all_holdings, _ = self.db.execute_query(all_holdings_query, params=(pid,))
        bonds_count = len(df_all_holdings[df_all_holdings["asset_type"] == "Bond"])
        bonds_weight = df_all_holdings[df_all_holdings["asset_type"] == "Bond"]["current_weight"].sum()

        # Query equity holdings only, joining sectors
        equity_query = """
        SELECT 
            h.holding_id,
            s.symbol,
            s.company_name,
            s.asset_type,
            COALESCE(sec.sector_name, 'Unclassified') AS sector_name,
            h.quantity,
            s.current_price,
            h.current_weight,
            h.cost_basis,
            (h.quantity * s.current_price) AS market_value
        FROM holdings h
        JOIN securities s ON h.security_id = s.security_id
        LEFT JOIN sectors sec ON s.sector_id = sec.sector_id
        WHERE h.portfolio_id = ? AND s.asset_type = 'Stock';
        """
        df_equities, duration = self.db.execute_query(equity_query, params=(pid,))

        if df_equities.empty:
            return {
                "portfolio_id": pid,
                "portfolio_name": pname,
                "total_equity_holdings": 0,
                "total_equity_weight": 0.0,
                "excluded_bonds_count": bonds_count,
                "sector_exposures": [],
                "summary": f"Portfolio '{pname}' (ID: {pid}) has no equity holdings.",
                "table": pd.DataFrame(),
            }

        total_equity_weight = df_equities["current_weight"].sum()
        total_market_value = df_equities["market_value"].sum()
        total_cost_basis = df_equities["cost_basis"].sum()

        # Group by sector
        grouped = df_equities.groupby("sector_name").agg(
            holding_count=("holding_id", "count"),
            raw_weight_sum=("current_weight", "sum"),
            market_value_sum=("market_value", "sum"),
            cost_basis_sum=("cost_basis", "sum"),
        ).reset_index()

        # Calculate percentages
        grouped["normalized_equity_exposure_pct"] = (
            (grouped["raw_weight_sum"] / total_equity_weight) * 100.0
        ).round(2)
        
        grouped["raw_portfolio_weight_pct"] = (
            grouped["raw_weight_sum"] * 100.0
        ).round(2)

        # Sort descending by normalized exposure
        grouped = grouped.sort_values(by="normalized_equity_exposure_pct", ascending=False).reset_index(drop=True)

        sector_exposures = []
        for _, row in grouped.iterrows():
            sector_exposures.append({
                "sector": row["sector_name"],
                "exposure_percentage": float(row["normalized_equity_exposure_pct"]),
                "raw_weight_percentage": float(row["raw_portfolio_weight_pct"]),
                "holding_count": int(row["holding_count"]),
                "market_value": float(row["market_value_sum"]),
                "cost_basis": float(row["cost_basis_sum"]),
            })

        # Format summary text and table
        summary_lines = [
            f"Sector Exposure Breakdown for '{pname}' (ID: {pid}):",
            f"• Strategy: {portfolio.get('strategy_type', 'N/A')} | Target Risk: {portfolio.get('target_risk_level', 'N/A')} | Status: {portfolio.get('status', 'N/A')}",
            f"• Total Equity Holdings: {len(df_equities)} | Total Equity Portfolio Weight: {total_equity_weight * 100:.1f}%",
        ]
        if bonds_count > 0:
            summary_lines.append(
                f"• Excluded Fixed Income: {bonds_count} bond holdings ({bonds_weight * 100:.1f}% weight) ignored per specification."
            )

        summary_lines.append("\nSector Exposures (Normalized across Equities):")
        for s in sector_exposures:
            bar = generate_ascii_bar(s["exposure_percentage"], max_width=20)
            summary_lines.append(
                f"  - {s['sector']:<24}: {s['exposure_percentage']:6.2f}% {bar} ({s['holding_count']} stocks, MktCap Value: {format_currency(s['market_value'])})"
            )

        # Pretty display table
        display_df = grouped[[
            "sector_name", "normalized_equity_exposure_pct", "raw_portfolio_weight_pct", "holding_count", "market_value_sum"
        ]].rename(columns={
            "sector_name": "Sector",
            "normalized_equity_exposure_pct": "Equity Exposure (%)",
            "raw_portfolio_weight_pct": "Portfolio Weight (%)",
            "holding_count": "Holdings",
            "market_value_sum": "Market Value ($)",
        })

        return {
            "portfolio_id": pid,
            "portfolio_name": pname,
            "total_equity_holdings": len(df_equities),
            "total_equity_weight": round(total_equity_weight, 4),
            "excluded_bonds_count": bonds_count,
            "sector_exposures": sector_exposures,
            "summary": "\n".join(summary_lines),
            "table": display_df,
        }
