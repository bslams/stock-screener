"""One-off manual smoke test: closes (SELLS) an existing open position on
your eToro DEMO account -- use this after test_etoro_order.py's BUY step
if you want to close the position in a separate run instead of doing the
full buy+sell round-trip in one go.

SAFETY: refuses to run unless ETORO_ACCOUNT_MODE=demo.

Usage (PowerShell):
    $env:ETORO_API_KEY  = "..."
    $env:ETORO_USER_KEY = "..."
    $env:ETORO_ACCOUNT_MODE = "demo"

    # List all open positions:
    python -m jobs.test_etoro_close

    # Close the open position for a specific symbol:
    python -m jobs.test_etoro_close AAPL
"""
import sys

import requests

from . import etoro_config as ecfg
from .etoro_client import EtoroClient, _field


def _call(label, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except requests.exceptions.HTTPError as exc:
        print(f"   HTTP error during {label}: {exc}")
        if exc.response is not None:
            print(f"   response body: {exc.response.text}")
        sys.exit(1)


def main(argv):
    symbol = argv[0].upper() if argv else None

    if ecfg.ACCOUNT_MODE != "demo":
        print("Refusing to run: ETORO_ACCOUNT_MODE must be 'demo' for this test script.")
        sys.exit(1)
    if not ecfg.API_KEY or not ecfg.USER_KEY:
        print("Missing ETORO_API_KEY / ETORO_USER_KEY environment variables.")
        sys.exit(1)

    client = EtoroClient(ecfg.API_KEY, ecfg.USER_KEY, "demo")

    print("Fetching open positions (P&L) ...")
    pnl = _call("get_pnl", client.get_pnl)
    positions = pnl.get("positions") or []
    if not positions:
        print("No open positions found.")
        return

    if symbol is None:
        print(f"Open positions ({len(positions)}):")
        for pos in positions:
            pid = _field(pos, "positionID", "positionId", "PositionID", "id")
            instr = _field(pos, "instrumentID", "instrumentId", "InstrumentId")
            amount = pos.get("amount")
            print(f"  positionId={pid} instrumentId={instr} amount={amount}")
        print("\nRe-run with a symbol to close it, e.g.: python -m jobs.test_etoro_close AAPL")
        return

    print(f"Resolving instrument id for {symbol} ...")
    instrument_id = _call("search_instrument", client.search_instrument, symbol)
    if instrument_id is None:
        print(f"Could not resolve instrument id for {symbol}")
        sys.exit(1)

    position = client.find_position(instrument_id, pnl)
    if position is None:
        print(f"No open position found for {symbol} (instrumentId={instrument_id}).")
        sys.exit(1)

    position_id = _field(position, "positionID", "positionId", "PositionID", "id")
    print(f"Found position_id={position_id} for {symbol}: {position}")

    print(f"Closing (SELL) position {position_id} ...")
    close_resp = _call("close_position", client.close_position, position_id, instrument_id)
    print(f"response: {close_resp}")
    print("Done -- position closed.")


if __name__ == "__main__":
    main(sys.argv[1:])
