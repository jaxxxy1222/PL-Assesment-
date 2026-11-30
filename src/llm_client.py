"""
LLM Client for Portfolio Analytics Agent.
Interfaces with Google Gemini via the google-genai SDK, with automatic graceful fallback
to deterministic pattern-based semantic reasoning when an API key is not configured or offline.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional
from google import genai
from google.genai import types

from .config import GEMINI_API_KEY, GEMINI_MODEL, ENABLE_CACHE
from .utils import logger


class GeminiClient:
    """Manages LLM queries for intent classification and Text-to-SQL generation."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key or GEMINI_API_KEY
        self.model_name = model or GEMINI_MODEL
        self.client = None
        self._cache: Dict[str, Any] = {}

        if self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
                logger.info(f"Gemini client initialized with model '{self.model_name}'.")
            except Exception as e:
                logger.warning(f"Failed to initialize Gemini client: {e}. Falling back to heuristic mode.")
                self.client = None
        else:
            logger.info("No GEMINI_API_KEY found. Operating in local pattern/heuristic fallback mode.")

    @property
    def is_available(self) -> bool:
        """Return True if Gemini live API client is ready."""
        return self.client is not None

    def classify_intent(self, question: str) -> Dict[str, Any]:
        """
        Determine whether user question requires text2sql or exposure_calculator tool.
        Returns:
            {
                "tool": "exposure_calculator" | "text2sql",
                "parameters": {...},
                "confidence": float,
                "reasoning": str
            }
        """
        cache_key = f"intent:{question.strip().lower()}"
        if ENABLE_CACHE and cache_key in self._cache:
            return self._cache[cache_key]

        # Check for exposure calculation intent using rule matching first
        q_lower = question.lower()
        exposure_keywords = [
            "sector exposure",
            "sector exposures",
            "exposure breakdown",
            "sector breakdown",
            "percentage exposures to each sector",
            "exposure calculator",
            "exposures for",
        ]

        is_exposure = any(k in q_lower for k in exposure_keywords)

        if is_exposure:
            # Extract target portfolio name from question
            portfolio_target = self._extract_portfolio_target(question)
            result = {
                "tool": "exposure_calculator",
                "parameters": {"portfolio_name": portfolio_target},
                "confidence": 0.95,
                "reasoning": f"Query specifically requests sector exposure breakdown for portfolio '{portfolio_target}'",
            }
            if ENABLE_CACHE:
                self._cache[cache_key] = result
            return result

        # If LLM is available, use structured prompt
        if self.is_available:
            try:
                prompt = f"""You are a query router for a portfolio analytics system.
Available Tools:
1. 'exposure_calculator': Use ONLY when the user specifically asks for sector exposures, sector exposure breakdown, or sector weight breakdown of a specific portfolio.
   Parameters needed: "portfolio_name" (string).
2. 'text2sql': Use for all other database questions (counting portfolios, filtering active funds, finding securities, top holdings, AUM sums, diversification metrics, prices, etc.).

Question: "{question}"

Respond with ONLY valid JSON:
{{
  "tool": "exposure_calculator" or "text2sql",
  "parameters": {{"portfolio_name": "..."}} (if exposure_calculator, else empty object),
  "reasoning": "brief explanation"
}}
"""
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        response_mime_type="application/json",
                    ),
                )
                parsed = json.loads(response.text.strip())
                if ENABLE_CACHE:
                    self._cache[cache_key] = parsed
                return parsed
            except Exception as e:
                logger.warning(f"Gemini API error during classification: {e}. Falling back to default.")

        # Default fallback
        result = {
            "tool": "text2sql",
            "parameters": {},
            "confidence": 0.90,
            "reasoning": "General database query classified as text2sql",
        }
        if ENABLE_CACHE:
            self._cache[cache_key] = result
        return result

    def _extract_portfolio_target(self, question: str) -> str:
        """Extract portfolio target name or mention from query."""
        q = question.lower()
        if "tech innovation" in q:
            return "Tech Innovation Fund"
        elif "international equity" in q:
            return "International Equity Fund"
        elif "growth equity" in q:
            return "Growth Equity Fund"
        elif "conservative income" in q:
            return "Conservative Income Fund"
        elif "balanced" in q:
            return "Balanced Portfolio"
        elif "esg" in q:
            return "ESG Sustainable Fund"
        elif "small cap" in q:
            return "Small Cap Value Fund"
        elif "dividend" in q:
            return "Dividend Aristocrats Fund"
        elif "emerging market" in q:
            return "Emerging Markets Fund"
        elif "total stock" in q:
            return "Total Stock Market Index Fund"
        elif "total bond" in q:
            return "Total Bond Market Index Fund"
        elif "total international" in q:
            return "Total International Index Fund"

        # Regex fallback: capture phrase after 'for' or 'in'
        m = re.search(r"(?:for|in)\s+([a-zA-Z0-9\s]+?)(?:\?|$|\.)", question, re.IGNORECASE)
        if m:
            return m.group(1).strip()
        return question.strip()

    def generate_sql(self, question: str, schema_context: str) -> Dict[str, Any]:
        """
        Generate a valid SQLite query for the natural language question.
        Returns:
            {
                "sql_query": str,
                "expected_result_type": "single_value" | "list" | "table",
                "explanation": str
            }
        """
        cache_key = f"sql:{question.strip().lower()}"
        if ENABLE_CACHE and cache_key in self._cache:
            return self._cache[cache_key]

        if self.is_available:
            try:
                prompt = f"""You are an expert SQLite database engineer for a financial portfolio database.
Given the database schema below and a user question, generate a single, highly performant, read-only SQLite query.

Database Schema:
{schema_context}

Important Rules:
1. Generate strictly read-only SQL (SELECT or WITH).
2. Use standard SQLite functions (e.g. ROUND, CAST, COUNT, SUM, AVG).
3. Determine expected_result_type:
   - 'single_value': if the query returns a single aggregate or scalar number (e.g. COUNT, SUM).
   - 'list': if the query returns a single column list of strings (e.g. portfolio names).
   - 'table': if the query returns multiple columns or rows.
4. Output ONLY valid JSON matching this schema:
{{
  "sql_query": "SELECT ...;",
  "expected_result_type": "single_value" | "list" | "table",
  "explanation": "brief explanation"
}}

User Question: "{question}"
"""
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        response_mime_type="application/json",
                    ),
                )
                parsed = json.loads(response.text.strip())
                if ENABLE_CACHE:
                    self._cache[cache_key] = parsed
                return parsed
            except Exception as e:
                logger.warning(f"Gemini API error during SQL generation: {e}. Falling back to heuristic.")

        # Fallback to None (will be handled by SQLQueryTool heuristics)
        return {
            "sql_query": "",
            "expected_result_type": "table",
            "explanation": "Heuristic fallback",
        }
