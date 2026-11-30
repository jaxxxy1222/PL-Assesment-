"""
Unit tests for ExposureCalculatorTool and SQLQueryTool.
"""

import unittest
import numpy as np
from src.database import DatabaseManager
from src.exposure_calculator import ExposureCalculatorTool
from src.sql_tool import SQLQueryTool


class TestTools(unittest.TestCase):
    def setUp(self):
        self.db = DatabaseManager()
        self.exposure_tool = ExposureCalculatorTool(db_manager=self.db)
        self.sql_tool = SQLQueryTool(db_manager=self.db)

    def test_exposure_calculator_tech_innovation_fund(self):
        res = self.exposure_tool.calculate_exposure("Tech Innovation Fund")
        self.assertEqual(res["portfolio_name"], "Tech Innovation Fund")
        self.assertEqual(res["total_equity_holdings"], 8)
        self.assertEqual(len(res["sector_exposures"]), 1)
        tech_exp = res["sector_exposures"][0]
        self.assertEqual(tech_exp["sector"], "Technology")
        self.assertTrue(np.isclose(tech_exp["exposure_percentage"], 100.0))

    def test_exposure_calculator_international_equity(self):
        res = self.exposure_tool.calculate_exposure("International Equity Fund")
        self.assertEqual(res["portfolio_name"], "International Equity Fund")
        self.assertEqual(res["total_equity_holdings"], 8)
        sectors = {s["sector"]: s["exposure_percentage"] for s in res["sector_exposures"]}
        self.assertIn("Energy", sectors)
        self.assertIn("Technology", sectors)
        self.assertIn("Automotive", sectors)
        self.assertIn("Consumer Staples", sectors)
        total_pct = sum(sectors.values())
        self.assertTrue(np.isclose(total_pct, 100.0, atol=0.1))

    def test_exposure_calculator_ignores_bonds(self):
        # Balanced Portfolio (ID 4) has both stocks and bonds
        res = self.exposure_tool.calculate_exposure("Balanced Portfolio")
        self.assertEqual(res["excluded_bonds_count"], 4, "Expected 4 bonds to be excluded")
        self.assertEqual(res["total_equity_holdings"], 4)
        sectors = [s["sector"] for s in res["sector_exposures"]]
        self.assertNotIn("Fixed Income", sectors)
        total_pct = sum(s["exposure_percentage"] for s in res["sector_exposures"])
        self.assertTrue(np.isclose(total_pct, 100.0, atol=0.1))

    def test_exposure_calculator_fuzzy_matching(self):
        res = self.exposure_tool.calculate_exposure("international equity")
        self.assertEqual(res["portfolio_name"], "International Equity Fund")

    def test_sql_tool_execution(self):
        res = self.sql_tool.execute_sql("SELECT COUNT(*) FROM portfolios;", expected_result_type="single_value")
        self.assertEqual(res.result_type, "single_value")
        self.assertEqual(res.formatted_result, "13")


if __name__ == "__main__":
    unittest.main()
