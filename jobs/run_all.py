"""Run the full daily pipeline: fetch -> screen -> performance -> news -> notify.

Usage:
    python -m jobs.run_all              # full S&P 500 run + send email
    python -m jobs.run_all --dry AAPL MSFT NVDA   # subset, no email
"""
import sys

from . import fetch_data
from . import screener
from . import performance
from . import news
from . import notify


def main(argv) -> None:
    dry = "--dry" in argv
    symbols = [a for a in argv if not a.startswith("--")]

    print("== Step 1/5: fetch data ==")
    fetch_data.main(symbols)
    print("== Step 2/5: screener ==")
    screener.main(symbols)
    print("== Step 3/5: performance dataset ==")
    performance.main(symbols)
    print("== Step 4/5: news ==")
    news.main()
    print("== Step 5/5: notify ==")
    notify.main(["--dry"] if dry else [])


if __name__ == "__main__":
    main(sys.argv[1:])

