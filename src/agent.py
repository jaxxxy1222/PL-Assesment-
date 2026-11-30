"""
Core Portfolio Agent orchestrating tools and LLM routing.
"""

import time
from typing import Any, Dict, List, Optional, Union
import pandas as pd

from .database import DatabaseManager
from .sql_tool import SQLQueryTool, SQLToolResult
from .exposure_calculator import ExposureCalculatorTool
from .llm_client import GeminiClient
from .utils import logger, Colors, colorize, dataframe_to_pretty_table


class AgentResponse:
    """Standardized response from the Portfolio Agent."""

    def __init__(
        self,
        question: str,
        tool_used: str,
        answer: str,
        result_type: str,
        sql_query: Optional[str] = None,
        raw_data: Any = None,
        execution_time_seconds: float = 0.0,
        success: bool = True,
        error_message: Optional[str] = None,
    ):
        self.question = question
        self.tool_used = tool_used
        self.answer = answer
        self.result_type = result_type
        self.sql_query = sql_query
        self.raw_data = raw_data
        self.execution_time_seconds = execution_time_seconds
        self.success = success
        self.error_message = error_message

    def to_dict(self) -> Dict[str, Any]:
        """Convert response to dictionary."""
        data_serialized = self.raw_data
        if isinstance(self.raw_data, pd.DataFrame):
            data_serialized = self.raw_data.to_dict(orient="records")

        return {
            "question": self.question,
            "tool_used": self.tool_used,
            "result_type": self.result_type,
            "success": self.success,
            "sql_query": self.sql_query,
            "answer": self.answer,
            "execution_time_seconds": round(self.execution_time_seconds, 4),
            "error_message": self.error_message,
            "data": data_serialized,
        }

    def print_terminal(self) -> None:
        """Pretty-print response to terminal."""
        print(colorize("\n" + "=" * 60, Colors.CYAN))
        print(f"{colorize('Question:', Colors.BOLD)} {self.question}")
        print(f"{colorize('Tool Selected:', Colors.YELLOW)} {self.tool_used}")
        if self.sql_query:
            print(f"{colorize('SQL Query:', Colors.BLUE)} {self.sql_query}")
        print(f"{colorize('Execution Time:', Colors.CYAN)} {self.execution_time_seconds:.4f}s")
        print(colorize("-" * 60, Colors.CYAN))
        if self.success:
            print(f"{colorize('Answer:', Colors.BOLD)}\n{self.answer}")
        else:
            print(f"{colorize('Error:', Colors.RED)} {self.error_message}")
        print(colorize("=" * 60 + "\n", Colors.CYAN))


class PortfolioAgent:
    """Agent that analyzes portfolio queries, routes to appropriate tools, and formats answers."""

    def __init__(
        self,
        db_manager: Optional[DatabaseManager] = None,
        llm_client: Optional[GeminiClient] = None,
    ):
        self.db = db_manager or DatabaseManager()
        self.llm = llm_client or GeminiClient()
        self.sql_tool = SQLQueryTool(db_manager=self.db)
        self.exposure_tool = ExposureCalculatorTool(db_manager=self.db)

    def answer_question(self, question: str) -> AgentResponse:
        """
        Process user question, determine intent, execute relevant tool, and return structured response.
        """
        start_time = time.perf_counter()
        clean_q = question.strip()
        if not clean_q:
            return AgentResponse(
                question=question,
                tool_used="none",
                answer="Please provide a valid question.",
                result_type="empty",
                success=False,
            )

        try:
            # Step 1: Intent Routing
            intent = self.llm.classify_intent(clean_q)
            tool_name = intent.get("tool", "text2sql")

            # Step 2: Route to Exposure Calculator Tool
            if tool_name == "exposure_calculator":
                portfolio_param = intent.get("parameters", {}).get("portfolio_name")
                if not portfolio_param:
                    portfolio_param = self.llm._extract_portfolio_target(clean_q)

                exposure_res = self.exposure_tool.calculate_exposure(portfolio_param)
                elapsed = time.perf_counter() - start_time

                return AgentResponse(
                    question=clean_q,
                    tool_used="exposure_calculator",
                    answer=exposure_res["summary"],
                    result_type="sector_exposure_breakdown",
                    raw_data=exposure_res["sector_exposures"],
                    execution_time_seconds=elapsed,
                    success=True,
                )

            # Step 3: Route to SQL Query Tool
            else:
                # First check deterministic heuristic / domain rules
                heuristic = self.sql_tool.generate_sql_heuristics(clean_q)
                if heuristic:
                    sql_query, result_type, explanation = heuristic
                else:
                    # Use LLM to generate SQL
                    schema_summary = self.db.get_schema_summary()
                    llm_sql_res = self.llm.generate_sql(clean_q, schema_summary)
                    sql_query = llm_sql_res.get("sql_query", "")
                    result_type = llm_sql_res.get("expected_result_type", "table")
                    explanation = llm_sql_res.get("explanation", "")

                if not sql_query:
                    raise ValueError(f"Could not generate a valid SQL query for question: '{clean_q}'")

                # Execute SQL query
                sql_result = self.sql_tool.execute_sql(
                    sql_query=sql_query,
                    expected_result_type=result_type,
                    explanation=explanation,
                )
                elapsed = time.perf_counter() - start_time

                return AgentResponse(
                    question=clean_q,
                    tool_used="text2sql",
                    answer=sql_result.formatted_result,
                    result_type=sql_result.result_type,
                    sql_query=sql_query,
                    raw_data=sql_result.dataframe,
                    execution_time_seconds=elapsed,
                    success=True,
                )

        except Exception as e:
            elapsed = time.perf_counter() - start_time
            logger.error(f"Error handling question '{clean_q}': {e}")
            return AgentResponse(
                question=clean_q,
                tool_used="error",
                answer=f"Error processing query: {str(e)}",
                result_type="error",
                execution_time_seconds=elapsed,
                success=False,
                error_message=str(e),
            )

    def interactive_cli(self) -> None:
        """Run an interactive REPL in the terminal."""
        print(colorize("\n" + "=" * 65, Colors.CYAN))
        print(colorize("   PORTFOLIO ANALYTICS AI AGENT (Interactive Mode)", Colors.BOLD))
        print(colorize("=" * 65, Colors.CYAN))
        print("Ask any question in plain English about portfolios, securities, AUM,")
        print("or ask for sector exposures (e.g. 'What are sector exposures for Tech Innovation Fund?')")
        print("Commands: 'exit' or 'quit' to leave | 'help' for examples | 'tables' to list tables\n")

        while True:
            try:
                user_input = input(colorize("Agent> ", Colors.GREEN)).strip()
                if not user_input:
                    continue

                if user_input.lower() in ("exit", "quit", "q"):
                    print(colorize("Exiting Portfolio Analytics Agent. Goodbye!", Colors.CYAN))
                    break

                if user_input.lower() == "help":
                    print("\nExample queries you can try:")
                    print(" 1. How many portfolios do we have in total?")
                    print(" 2. What are the names of all active portfolios?")
                    print(" 3. Which securities are in the Technology sector?")
                    print(" 4. What is the total Assets Under Management (AUM) for portfolios with high target risk level?")
                    print(" 5. Show me the top 5 holdings by cost basis in the Growth Equity Fund")
                    print(" 6. What is the average current price of securities in each sector?")
                    print(" 7. What are the sector exposures for the Tech Innovation Fund?")
                    print(" 8. Calculate the sector exposure breakdown for international equity\n")
                    continue

                if user_input.lower() == "tables":
                    tables = self.db.get_table_names()
                    print(f"Database tables: {', '.join(tables)}")
                    continue

                response = self.answer_question(user_input)
                response.print_terminal()

            except (KeyboardInterrupt, EOFError):
                print(colorize("\nSession ended.", Colors.CYAN))
                break
