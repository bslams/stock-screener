"""One-off manual smoke test: places a real BUY on your eToro DEMO account,
verifies the position exists, then fully closes it (SELL) -- proving the
order-placement code path works end-to-end.

SAFETY: refuses to run unless ETORO_ACCOUNT_MODE=demo. Never touches a
"real" account. This bypasses the CDC signal logic in etoro_bot.py on
purpose -- it's just for proving connectivity/order plumbing.

Usage (PowerShell):
    $env:ETORO_API_KEY  = "..."
    $env:ETORO_USER_KEY = "..."
    $env:ETORO_ACCOUNT_MODE = "demo"
    python -m jobs.test_etoro_order AAPL 100
"""
import sys
import time

import requests

from . import etoro_config as ecfg
from .etoro_client import EtoroClient, EtoroError, _field


def _call(label, fn, *args, **kwargs):
    """Call fn and, on HTTP error, print eToro's response body before exiting."""
    try:
        return fn(*args, **kwargs)
    except requests.exceptions.HTTPError as exc:
        print(f"   HTTP error during {label}: {exc}")
        if exc.response is not None:
            print(f"   response body: {exc.response.text}")
        sys.exit(1)


def main(argv):
    symbol = (argv[0] if argv else "AAPL").upper()
    amount = float(argv[1]) if len(argv) > 1 else 100.0

    if ecfg.ACCOUNT_MODE != "demo":
        print("Refusing to run: ETORO_ACCOUNT_MODE must be 'demo' for this test script.")
        sys.exit(1)
    if not ecfg.API_KEY or not ecfg.USER_KEY:
        print("Missing ETORO_API_KEY / ETORO_USER_KEY environment variables.")
        sys.exit(1)

    client = EtoroClient(ecfg.API_KEY, ecfg.USER_KEY, "demo")

    print(f"1) Searching instrument id for {symbol} ...")
    instrument_id = _call("search_instrument", client.search_instrument, symbol)
    if instrument_id is None:
        print(f"Could not resolve instrument id for {symbol}")
        sys.exit(1)
    print(f"   instrumentId={instrument_id}")

    print(f"2) Opening market BUY of ${amount:.2f} on {symbol} (demo) ...")
    buy_resp = _call("open_buy", client.open_buy, symbol, instrument_id, amount)
    print(f"   response: {buy_resp}")

    print("3) Waiting a moment, then fetching P&L to find the new position ...")
    time.sleep(3)
    pnl = _call("get_pnl", client.get_pnl)
    position = client.find_position(instrument_id, pnl)
    if position is None:
        print("   WARNING: could not find the position in /pnl yet (may need more time). "
              "Full pnl payload:")
        print(pnl)
        sys.exit(1)
    position_id = _field(position, "positionID", "positionId", "PositionID", "id")
    print(f"   found position_id={position_id}: {position}")

    print(f"4) Closing (SELL) position {position_id} ...")
    close_resp = _call("close_position", client.close_position, position_id, instrument_id)
    print(f"   response: {close_resp}")

    print("Done -- buy and sell round-trip succeeded.")


if __name__ == "__main__":
    main(sys.argv[1:])
