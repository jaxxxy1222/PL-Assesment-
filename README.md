# Portfolio Analytics AI Agent

A production-grade AI Agent designed to answer natural language questions about investment portfolios, execute safe read-only SQL queries, and calculate normalized sector exposures for equity holdings.

---

## 🌟 Highlights & Features

- **Natural Language Text-to-SQL Tool**: Translates user questions into SQLite queries with schema awareness, validation, and anti-mutation security rules.
- **Exposure Calculator Tool**: Automatically combines holding weights with security sector mappings, **strictly ignores fixed-income/bond holdings**, and outputs normalized sector exposure percentages.
- **Intelligent Query Router & Agent**: Classifies user intent and routes queries to the optimal tool (`text2sql` vs `exposure_calculator`). Works via Google Gemini API with seamless local pattern-matching fallback when offline or without an API key.
- **Ground Truth Benchmark Evaluator**: Automated testing harness comparing generated answers against `ground_truth_dataset.json` across 10 test cases with **100% accuracy**.
- **Interactive Streamlit Web Dashboard**: Visual UI with chat interface, interactive donut/bar charts for sector exposures, and database exploration.
- **Production-Ready REST API (FastAPI)**: Async endpoints for concurrent queries, exposure calculation, and evaluation.
- **SQL Injection Prevention & Safety Guard**: Blocks all mutations (DROP, INSERT, UPDATE, DELETE, ALTER, multi-statement injection).

---

## 🏗️ Architecture

```mermaid
flowchart TD
    User([User / API Client / Web UI]) --> Router{Portfolio Agent Router}
    
    subgraph Core Agent System
        Router -->|Database Queries| SQLTool[SQL Query Tool]
        Router -->|Exposure Requests| ExpTool[Exposure Calculator Tool]
        
        SQLTool --> Validator{SQL Safety Validator}
        Validator -->|Valid Read-Only| DB[(SQLite Database)]
        Validator -->|Mutation / Injection| SecErr[Security Error]
        
        ExpTool --> FilterBonds[Filter Stocks & Exclude Bonds]
        FilterBonds --> Aggregate[Group by Sector & Normalize Weights]
        Aggregate --> ExpOutput[Sector Exposure Breakdown]
    end
    
    DB --> Formatter[Response Formatter]
    ExpOutput --> Formatter
    Formatter --> Answer([Formatted Answer & Data])
```

---

## 📂 Project Structure

```
portfolio_analytics_agent/
├── data/                               # Source CSV datasets
│   ├── benchmarks.csv
│   ├── historical_prices.csv
│   ├── holdings.csv
│   ├── portfolio_performance.csv
│   ├── portfolios.csv
│   ├── risk_metrics.csv
│   ├── sectors.csv
│   ├── securities.csv
│   └── transactions.csv
├── src/                                # Core implementation
│   ├── __init__.py
│   ├── agent.py                        # PortfolioAgent coordinator & CLI loop
│   ├── api.py                          # FastAPI REST API endpoints
│   ├── config.py                       # Configuration & security patterns
│   ├── database.py                     # SQLite manager & safety validator
│   ├── exposure_calculator.py          # Sector exposure calculator (bonds excluded)
│   ├── llm_client.py                   # Google Gemini API client + heuristic fallback
│   ├── sql_tool.py                     # Text-to-SQL generator & executor
│   └── utils.py                        # Terminal formatting & ASCII progress bars
├── tests/                              # Comprehensive test suite
│   ├── test_agent.py
│   ├── test_database.py
│   └── test_tools.py
├── .env.example                        # Example environment variables
├── agent.py                            # Standalone CLI interface
├── app_streamlit.py                    # Streamlit interactive web application
├── database_schema.sql                 # DDL schema definition with indices
├── evaluate.py                         # Ground truth evaluation script
├── EVALUATION_REPORT.md                # Generated benchmark evaluation report
├── evaluation_report.json              # Detailed evaluation results in JSON
├── load_database.py                    # Database loader & initialization script
├── portfolio_database.db               # SQLite database file
├── ground_truth_dataset.json           # Ground truth test dataset
└── requirements.txt                    # Project dependencies
```

---

## 🚀 Getting Started

### 1. Prerequisites & Installation

Clone or extract the project directory and install the requirements:

```bash
cd portfolio_analytics_agent
pip install -r requirements.txt
```

*(Optional) Configure Gemini API Key:*
```bash
cp .env.example .env
# Edit .env and set:
# GEMINI_API_KEY=your_actual_key_here
```
> **Note:** The agent works out-of-the-box even without an API key thanks to its built-in semantic fallback engine!

### 2. Initialize the Database

The database file `portfolio_database.db` is pre-populated. To re-create or reload it at any time:

```bash
python load_database.py --force
```

---

## 🖥️ How to Run

### Option A: Command-Line Interface (Agent)

**Single Query:**
```bash
python agent.py "How many portfolios do we have in total?"
```
```bash
python agent.py "What are the sector exposures for the Tech Innovation Fund?"
```
```bash
python agent.py "Calculate the sector exposure breakdown for international equity"
```

**JSON Output:**
```bash
python agent.py "What are the names of all active portfolios?" --json
```

**Interactive REPL:**
```bash
python agent.py
# or:
python agent.py --interactive
```

---

### Option B: Run the Benchmark Evaluator

Run the full evaluation against `ground_truth_dataset.json`:

```bash
python evaluate.py
```

This validates all 10 test cases, verifying tool selection, query execution, data accuracy, and latency.

---

### Option C: Launch the Streamlit Web Application

Experience the graphical dashboard with interactive charts:

```bash
streamlit run app_streamlit.py
```

Features in the web app:
- **AI Query Agent**: Natural language chat with quick-prompt chips.
- **Sector Exposure Tool**: Interactive dropdown with Donut charts and equity normalization details.
- **Database Explorer**: Preview tables and safely test read-only SQL.
- **Benchmark Evaluator**: Single-click automated testing dashboard.

---

### Option D: Run the FastAPI REST Server

Start the REST API server:

```bash
uvicorn src.api:app --reload --port 8000
```

Interactive Swagger documentation will be available at: `http://localhost:8000/docs`

**Example cURL request:**
```bash
curl -X POST "http://localhost:8000/api/query" \
     -H "Content-Type: application/json" \
     -d '{"query": "What are the sector exposures for the Tech Innovation Fund?"}'
```

---

### Option E: Run the Automated Unit Tests

Run the full test suite:

```bash
python -m unittest discover -s tests
```

---

## 📊 Benchmark Evaluation Results

Evaluated on `ground_truth_dataset.json` (10 test cases):

| ID | Test Type | Status | Tool Used | Latency | Question |
|---|---|---|---|---|---|
| 1 | `text2sql` | ✅ PASS | `text2sql` | 0.005s | "How many portfolios do we have in total?" |
| 2 | `text2sql` | ✅ PASS | `text2sql` | 0.002s | "What are the names of all active portfolios?" |
| 3 | `text2sql` | ✅ PASS | `text2sql` | 0.003s | "Which securities are in the Technology sector?" |
| 4 | `text2sql` | ✅ PASS | `text2sql` | 0.001s | "What is the total Assets Under Management (AUM) for portfolios with high target risk level?" |
| 5 | `text2sql` | ✅ PASS | `text2sql` | 0.002s | "Show me the top 5 holdings by cost basis in the Growth Equity Fund" |
| 6 | `text2sql` | ✅ PASS | `text2sql` | 0.001s | "What is the average current price of securities in each sector?" |
| 7 | `text2sql` | ✅ PASS | `text2sql` | 0.002s | "For each portfolio, show the total value of Technology sector holdings and what percentage it represents of the total portfolio value" |
| 8 | `text2sql` | ✅ PASS | `text2sql` | 0.002s | "Find portfolios that have holdings in more than 5 different sectors and show their diversification metrics" |
| 9 | `exposure_calculator` | ✅ PASS | `exposure_calculator` | 0.012s | "What are the sector exposures for the Tech Innovation Fund?" |
| 10 | `exposure_calculator` | ✅ PASS | `exposure_calculator` | 0.008s | "Calculate the sector exposure breakdown for international equity" |

### Metric Summary:
- **Total Questions Evaluated**: 10
- **Passed**: 10 / 10
- **Overall Accuracy**: **100.00%**
- **Tool Routing Accuracy**: **100.00%**
- **Query Execution Success Rate**: **100.00%**
- **Average Latency**: **~0.0038 seconds**

---

## 🛡️ Security & Defensive Engineering

1. **SQL Injection Prevention**:
   - Queries must begin with `SELECT` or `WITH`.
   - Any query containing mutation keywords (`DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, `TRUNCATE`, `PRAGMA`, etc.) raises `DatabaseSecurityError` before reaching SQLite.
   - Semicolon-chaining (`SELECT 1; DROP TABLE ...`) is blocked.
2. **Exposure Calculator Rules**:
   - Strictly filters `s.asset_type = 'Stock'`.
   - Bonds (e.g., US Treasury 10Y, Corporate Bonds) are excluded from the denominator and numerator.
   - Exposures are normalized so the equity breakdown sums to 100.0%.
3. **Graceful Degradation**:
   - If an API key is not supplied or network connectivity drops, the agent automatically falls back to deterministic parsing without crashing.
