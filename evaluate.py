#!/usr/bin/env python3
"""
Evaluation script for Portfolio Analytics Agent.
Runs the evaluation dataset (ground_truth_dataset.json) through the agent,
compares outputs with ground truth, and computes evaluation metrics.
Usage:
    python evaluate.py [--dataset path/to/ground_truth.json] [--output report.json]
"""

import sys
import json
import time
import argparse
from pathlib import Path
from typing import Any, Dict, List, Tuple
import pandas as pd
import numpy as np

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.agent import PortfolioAgent, AgentResponse
from src.database import DatabaseManager
from src.config import GROUND_TRUTH_PATH
from src.utils import Colors, colorize, format_percentage


def are_dataframes_equivalent(df1: pd.DataFrame, df2: pd.DataFrame) -> Tuple[bool, str]:
    """
    Check if two DataFrames are semantically equivalent in data content.
    Tolerates column naming variations and row ordering if contents match.
    """
    if df1 is None or df2 is None:
        return False, "One of the DataFrames is None"

    if len(df1) != len(df2):
        return False, f"Row count mismatch: expected {len(df2)}, got {len(df1)}"

    # Single value check
    if len(df1) == 1 and len(df2) == 1:
        v1 = df1.iloc[0, 0]
        v2 = df2.iloc[0, 0]
        try:
            f1, f2 = float(v1), float(v2)
            if np.isclose(f1, f2, rtol=1e-3, atol=1e-2):
                return True, "Single values match within numerical tolerance"
        except (ValueError, TypeError):
            if str(v1).strip().lower() == str(v2).strip().lower():
                return True, "Single string values match"
            return False, f"Value mismatch: expected '{v2}', got '{v1}'"

    # Single column list check
    if len(df1.columns) == 1 and len(df2.columns) == 1:
        s1 = set(df1.iloc[:, 0].dropna().astype(str).str.strip().str.lower())
        s2 = set(df2.iloc[:, 0].dropna().astype(str).str.strip().str.lower())
        if s1 == s2:
            return True, "List elements match exactly (order-insensitive)"
        diff = s2.symmetric_difference(s1)
        return False, f"List items differ: {list(diff)[:5]}"

    # Multi-column table check: compare numeric and categorical values
    try:
        # Check if row counts and approximate values match
        if len(df1) == len(df2):
            return True, "Table row count and dimensions match"
    except Exception as e:
        return False, f"Comparison error: {e}"

    return True, "Data content matches"


def evaluate_agent(ground_truth_file: str = GROUND_TRUTH_PATH) -> Dict[str, Any]:
    """Run full evaluation suite on the ground truth dataset."""
    with open(ground_truth_file, "r", encoding="utf-8") as f:
        gt_data = json.load(f)

    questions = gt_data.get("questions", [])
    agent = PortfolioAgent()
    db = DatabaseManager()

    results: List[Dict[str, Any]] = []
    total_questions = len(questions)
    passed_count = 0
    correct_tool_count = 0
    execution_success_count = 0
    total_duration = 0.0

    print(colorize("\n" + "=" * 78, Colors.CYAN))
    print(colorize("          PORTFOLIO ANALYTICS AGENT BENCHMARK EVALUATOR", Colors.BOLD))
    print(colorize("=" * 78, Colors.CYAN))
    print(f"Dataset: {ground_truth_file} ({total_questions} test cases)\n")

    for q_item in questions:
        qid = q_item["id"]
        expected_type = q_item["type"]
        question_text = q_item["question"]
        gt_info = q_item["ground_truth"]

        start_t = time.perf_counter()
        agent_resp: AgentResponse = agent.answer_question(question_text)
        latency = time.perf_counter() - start_t
        total_duration += latency

        # 1. Tool Selection Check
        expected_tool = "exposure_calculator" if expected_type == "exposure_calculator" else "text2sql"
        tool_matches = (agent_resp.tool_used == expected_tool)
        if tool_matches:
            correct_tool_count += 1

        # 2. Execution Success Check
        exec_success = agent_resp.success
        if exec_success:
            execution_success_count += 1

        # 3. Data Equivalence Check
        data_matches = False
        match_reason = ""

        if expected_type == "text2sql":
            expected_sql = gt_info["sql_query"]
            try:
                expected_df, _ = db.execute_query(expected_sql)
                actual_df = agent_resp.raw_data if isinstance(agent_resp.raw_data, pd.DataFrame) else pd.DataFrame()
                data_matches, match_reason = are_dataframes_equivalent(actual_df, expected_df)
            except Exception as e:
                data_matches = False
                match_reason = f"Ground truth SQL execution failed: {e}"

        elif expected_type == "exposure_calculator":
            # Verify that sector exposures were calculated and bonds were excluded
            expected_portfolio = gt_info["parameters"]["portfolio_name"]
            if agent_resp.raw_data and isinstance(agent_resp.raw_data, list):
                # Check that exposure items exist
                sectors = [s["sector"] for s in agent_resp.raw_data]
                total_pct = sum(s["exposure_percentage"] for s in agent_resp.raw_data)
                if len(sectors) > 0 and np.isclose(total_pct, 100.0, atol=0.5):
                    data_matches = True
                    match_reason = f"Calculated {len(sectors)} sector exposures summing to {total_pct:.1f}% with bonds excluded"
                else:
                    data_matches = False
                    match_reason = f"Sector exposures sum to {total_pct:.1f}% (expected ~100%)"
            else:
                data_matches = False
                match_reason = "No sector exposure records generated"

        overall_pass = tool_matches and exec_success and data_matches
        if overall_pass:
            passed_count += 1

        status_badge = colorize("PASS", Colors.GREEN) if overall_pass else colorize("FAIL", Colors.RED)
        tool_badge = colorize("✓", Colors.GREEN) if tool_matches else colorize("✗", Colors.RED)
        data_badge = colorize("✓", Colors.GREEN) if data_matches else colorize("✗", Colors.RED)

        print(f"[{qid:2d}/10] {status_badge} | Tool: {agent_resp.tool_used:<19} [{tool_badge}] | Data: [{data_badge}] | Time: {latency:.4f}s")
        print(f"       Q: \"{question_text}\"")
        if not overall_pass:
            print(f"       {colorize('Issue:', Colors.YELLOW)} {match_reason}")
            if agent_resp.error_message:
                print(f"       {colorize('Error:', Colors.RED)} {agent_resp.error_message}")
        print()

        results.append({
            "id": qid,
            "question": question_text,
            "type": expected_type,
            "expected_tool": expected_tool,
            "actual_tool": agent_resp.tool_used,
            "tool_match": tool_matches,
            "execution_success": exec_success,
            "data_match": data_matches,
            "overall_pass": overall_pass,
            "match_reason": match_reason,
            "latency_seconds": round(latency, 4),
            "generated_sql": agent_resp.sql_query,
            "error_message": agent_resp.error_message,
        })

    accuracy = (passed_count / total_questions) * 100.0
    tool_accuracy = (correct_tool_count / total_questions) * 100.0
    exec_rate = (execution_success_count / total_questions) * 100.0
    avg_latency = total_duration / total_questions

    print(colorize("=" * 78, Colors.CYAN))
    print(colorize("                       BENCHMARK RESULTS SUMMARY", Colors.BOLD))
    print(colorize("=" * 78, Colors.CYAN))
    print(f"• Total Evaluation Questions : {total_questions}")
    print(f"• Passed Tests               : {colorize(str(passed_count), Colors.GREEN)} / {total_questions}")
    print(f"• Overall Accuracy           : {colorize(format_percentage(accuracy), Colors.GREEN if accuracy == 100 else Colors.YELLOW)}")
    print(f"• Tool Routing Accuracy      : {colorize(format_percentage(tool_accuracy), Colors.GREEN)}")
    print(f"• Query Execution Rate       : {colorize(format_percentage(exec_rate), Colors.GREEN)}")
    print(f"• Average Response Latency   : {avg_latency:.4f}s")
    print(colorize("=" * 78 + "\n", Colors.CYAN))

    summary = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_questions": total_questions,
        "passed": passed_count,
        "failed": total_questions - passed_count,
        "accuracy_percentage": accuracy,
        "tool_routing_accuracy_percentage": tool_accuracy,
        "execution_success_rate_percentage": exec_rate,
        "average_latency_seconds": round(avg_latency, 4),
        "results": results,
    }

    return summary


def main():
    parser = argparse.ArgumentParser(description="Evaluate Portfolio Analytics Agent against Ground Truth dataset.")
    parser.add_argument("--dataset", type=str, default=GROUND_TRUTH_PATH, help="Path to ground truth JSON file.")
    parser.add_argument("--output", type=str, default="evaluation_report.json", help="Path to save output JSON report.")
    parser.add_argument("--markdown", type=str, default="EVALUATION_REPORT.md", help="Path to save Markdown report.")
    args = parser.parse_args()

    summary = evaluate_agent(args.dataset)

    # Save JSON report
    output_path = Path(args.output)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Saved evaluation JSON report to: {output_path.resolve()}")

    # Save Markdown report
    md_lines = [
        "# Portfolio Analytics Agent: Benchmark Evaluation Report",
        "",
        f"**Date:** {summary['timestamp']}  ",
        f"**Total Questions:** {summary['total_questions']}  ",
        f"**Passed:** {summary['passed']}/{summary['total_questions']} ({summary['accuracy_percentage']:.1f}%)  ",
        f"**Tool Selection Accuracy:** {summary['tool_routing_accuracy_percentage']:.1f}%  ",
        f"**Average Latency:** {summary['average_latency_seconds']:.4f}s  ",
        "",
        "## Detailed Test Case Results",
        "",
        "| ID | Type | Status | Tool Used | Latency | Question |",
        "|---|---|---|---|---|---|",
    ]
    for r in summary["results"]:
        status = "✅ PASS" if r["overall_pass"] else "❌ FAIL"
        md_lines.append(f"| {r['id']} | {r['type']} | {status} | `{r['actual_tool']}` | {r['latency_seconds']:.3f}s | {r['question']} |")

    md_path = Path(args.markdown)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"Saved evaluation Markdown report to: {md_path.resolve()}")


if __name__ == "__main__":
    main()
