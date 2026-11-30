"""
Unit tests for DatabaseManager and SQL Security.
"""

import unittest
from src.database import DatabaseManager, DatabaseSecurityError


class TestDatabaseManager(unittest.TestCase):
    def setUp(self):
        self.db = DatabaseManager()

    def test_database_tables_exist(self):
        tables = self.db.get_table_names()
        expected = [
            "benchmarks",
            "historical_prices",
            "holdings",
            "portfolio_performance",
            "portfolios",
            "risk_metrics",
            "sectors",
            "securities",
            "transactions",
        ]
        for exp in expected:
            self.assertIn(exp, tables, f"Expected table '{exp}' not found in database.")

    def test_database_row_counts(self):
        portfolios = self.db.get_all_portfolios()
        self.assertEqual(len(portfolios), 13, f"Expected 13 portfolios, got {len(portfolios)}")

    def test_sql_safety_blocks_mutations(self):
        forbidden_queries = [
            "DROP TABLE portfolios;",
            "DELETE FROM holdings WHERE holding_id = 1;",
            "INSERT INTO portfolios (portfolio_name) VALUES ('Hacked');",
            "UPDATE portfolios SET total_aum = 0;",
            "ALTER TABLE portfolios ADD COLUMN hacked TEXT;",
            "TRUNCATE TABLE securities;",
            "SELECT * FROM portfolios; DROP TABLE securities;",
        ]

        for q in forbidden_queries:
            with self.assertRaises(DatabaseSecurityError):
                self.db.execute_query(q)

    def test_safe_read_only_query(self):
        df, duration = self.db.execute_query("SELECT COUNT(*) as count FROM portfolios;")
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["count"], 13)
        self.assertGreater(duration, 0.0)


if __name__ == "__main__":
    unittest.main()
