"""
Unit tests for PortfolioAgent end-to-end integration.
"""

import unittest
from src.agent import PortfolioAgent


class TestPortfolioAgent(unittest.TestCase):
    def setUp(self):
        self.agent = PortfolioAgent()

    def test_agent_routes_to_sql_tool(self):
        resp = self.agent.answer_question("How many portfolios do we have in total?")
        self.assertTrue(resp.success)
        self.assertEqual(resp.tool_used, "text2sql")
        self.assertIn("13", resp.answer)

    def test_agent_routes_to_exposure_calculator(self):
        resp = self.agent.answer_question("What are the sector exposures for the Tech Innovation Fund?")
        self.assertTrue(resp.success)
        self.assertEqual(resp.tool_used, "exposure_calculator")
        self.assertIn("Technology", resp.answer)
        self.assertIn("100.00%", resp.answer)

    def test_agent_handles_empty_query(self):
        resp = self.agent.answer_question("")
        self.assertFalse(resp.success)


if __name__ == "__main__":
    unittest.main()
