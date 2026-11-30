#!/usr/bin/env python3
"""
CLI script to initialize or reload the SQLite portfolio database from CSVs.
Usage:
    python load_database.py [--force]
"""

import sys
import argparse
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.database import DatabaseManager
from src.utils import logger, Colors, colorize


def main():
    parser = argparse.ArgumentParser(description="Initialize and populate Portfolio SQLite Database.")
    parser.add_argument("--force", action="store_true", help="Re-initialize schema and reload all CSV data.")
    args = parser.parse_args()

    print(colorize("================================================", Colors.CYAN))
    print(colorize("   Portfolio Database Loader & Initializer", Colors.BOLD))
    print(colorize("================================================", Colors.CYAN))

    db = DatabaseManager()
    
    if args.force:
        logger.info("Force flag specified. Recreating database schema...")
        db.init_db()
        db.load_data()
    else:
        logger.info("Ensuring database schema and data are loaded...")
        db.init_db()
        counts = db.load_data()
        for tbl, count in counts.items():
            print(f"  {colorize('✓', Colors.GREEN)} Loaded {count:5d} records into '{tbl}'")

    print(colorize("\nDatabase ready at: " + db.db_path, Colors.GREEN))
    tables = db.get_table_names()
    print(f"Total tables: {len(tables)}: {', '.join(tables)}")


if __name__ == "__main__":
    main()
