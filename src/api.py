"""
Production-ready FastAPI REST API for Portfolio Analytics Agent.
Supports concurrent requests, input validation, and structured responses.
"""

from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .agent import PortfolioAgent
from .database import DatabaseManager
from .exposure_calculator import ExposureCalculatorTool
from .config import GROUND_TRUTH_PATH

app = FastAPI(
    title="Portfolio Analytics AI Agent API",
    description="REST API for natural language querying of portfolios, securities, and sector exposure analytics.",
    version="1.0.0",
)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared agent instance
agent = PortfolioAgent()


# Request & Response Schemas
class QueryRequest(BaseModel):
    query: str = Field(..., description="Natural language question about portfolios, securities, or sector exposure.", example="How many portfolios do we have in total?")


class QueryResponse(BaseModel):
    question: str
    tool_used: str
    result_type: str
    success: bool
    sql_query: Optional[str] = None
    answer: str
    execution_time_seconds: float
    error_message: Optional[str] = None
    data: Any = None


class SectorExposureItem(BaseModel):
    sector: str
    exposure_percentage: float
    raw_weight_percentage: float
    holding_count: int
    market_value: float
    cost_basis: float


class PortfolioExposureResponse(BaseModel):
    portfolio_id: int
    portfolio_name: str
    total_equity_holdings: int
    total_equity_weight: float
    excluded_bonds_count: int
    sector_exposures: List[SectorExposureItem]
    summary: str


@app.get("/", tags=["Health"])
def root():
    return {
        "service": "Portfolio Analytics AI Agent API",
        "status": "healthy",
        "version": "1.0.0",
        "docs_url": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check():
    db_tables = agent.db.get_table_names()
    return {
        "status": "healthy",
        "database_connected": bool(db_tables),
        "tables_count": len(db_tables),
    }


@app.post("/api/query", response_model=QueryResponse, tags=["Agent"])
def query_agent(request: QueryRequest):
    """Ask any question to the Portfolio Analytics Agent."""
    if not request.query.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query string cannot be empty.")
    
    response = agent.answer_question(request.query)
    return response.to_dict()


@app.get("/api/portfolios", tags=["Data"])
def list_portfolios():
    """List all available portfolios."""
    return agent.db.get_all_portfolios()


@app.get("/api/exposure/{portfolio_identifier}", response_model=PortfolioExposureResponse, tags=["Analytics"])
def get_portfolio_exposure(portfolio_identifier: str):
    """
    Calculate sector exposures for equities within a specific portfolio (ignoring bonds).
    Accepts portfolio ID or portfolio name.
    """
    tool = ExposureCalculatorTool(agent.db)
    try:
        res = tool.calculate_exposure(portfolio_identifier)
        return {
            "portfolio_id": res["portfolio_id"],
            "portfolio_name": res["portfolio_name"],
            "total_equity_holdings": res["total_equity_holdings"],
            "total_equity_weight": res["total_equity_weight"],
            "excluded_bonds_count": res["excluded_bonds_count"],
            "sector_exposures": res["sector_exposures"],
            "summary": res["summary"],
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@app.post("/api/evaluate", tags=["Evaluation"])
def run_evaluation():
    """Trigger the evaluation suite against ground truth dataset."""
    import evaluate
    summary = evaluate.evaluate_agent(GROUND_TRUTH_PATH)
    return summary
