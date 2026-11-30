#!/usr/bin/env python3
"""
Main CLI entrypoint for Portfolio Analytics Agent.
Usage:
    python agent.py "How many portfolios do we have in total?"
    python agent.py --query "What are the sector exposures for Tech Innovation Fund?"
    python agent.py --interactive
    python agent.py --eval
"""

import sys
import json
import argparse
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.agent import PortfolioAgent
from src.utils import Colors, colorize


def main():
    parser = argparse.ArgumentParser(
        description="Portfolio Analytics AI Agent - Query portfolios, securities, and sector exposures."
    )
    parser.add_argument(
        "positional_query",
        nargs="?",
        default=None,
        help="Natural language question to ask the agent.",
    )
    parser.add_argument(
        "-q", "--query",
        type=str,
        default=None,
        help="Natural language question to ask the agent.",
    )
    parser.add_argument(
        "-i", "--interactive",
        action="store_true",
        help="Launch interactive conversation REPL.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output response as structured JSON.",
    )
    parser.add_argument(
        "--eval",
        action="store_true",
        help="Run ground truth evaluation benchmark.",
    )

    args = parser.parse_args()

    if args.eval:
        import evaluate
        evaluate.main()
        return

    agent = PortfolioAgent()

    # Determine query from positional or flag
    query = args.query or args.positional_query

    if query:
        response = agent.answer_question(query)
        if args.json:
            print(json.dumps(response.to_dict(), indent=2, default=str))
        else:
            response.print_terminal()
    else:
        # Default to interactive mode if no arguments provided
        agent.interactive_cli()


if __name__ == "__main__":
    main()
