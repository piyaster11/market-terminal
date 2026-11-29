#!/usr/bin/env python3
"""Print a live feed check table: panel, call, symbol, value, timestamp. No API keys."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import refresh_data as rd

if __name__ == "__main__":
    # Reuse the refresh path so the check writes the same files when run from a clone.
    # A --dry flag would still call feeds; always print the table.
    rc = rd.main()
    sys.exit(rc)
