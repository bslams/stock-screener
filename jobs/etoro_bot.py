"""Automated CDC Action Zone trading bot for eToro (Day timeframe).

Intended to run once per weekday, shortly after the US market close (see
.github/workflows/etoro_bot.yml). For each symbol in etoro_config.SYMBOLS:

  1. Fetch daily candles and compute the CDC Action Zone signal -- the exact
     same algorithm used by the app's chart overlay and Backtest panel (see
     indicators.cdc_action_zone / frontend/src/lib/indicators.js).
  2. If the LAST candle is a fresh Buy signal and we don't already hold a
     position in that instrument -> buy an equal 1/N share of account equity
     (N = number of watched symbols).
  3. If the LAST candle is a fresh Sell signal and we DO hold a position ->
     fully close it.

SAFETY: defaults to DRY_RUN=true (see etoro_config.py). In dry-run, if
credentials are configured the bot still *reads* your real account state
(cash/positions) so the log shows exactly what it WOULD have done, but it
never calls the order/close endpoints. Set the ETORO_DRY_RUN=false repo
variable only after you've reviewed several dry-run logs and are confident
in the signals -- this places REAL trades with REAL money once enabled
against ETORO_ACCOUNT_MODE=real.

Usage:
    python -m jobs.etoro_bot                 # run the full watch list
    python -m jobs.etoro_bot AAPL MSFT       # run a subset (testing)
"""
import json
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from . import etoro_config as ecfg
from . import fetch_data
from . import indicators
from . import redis_store
from .etoro_client import EtoroClient, EtoroError, _field


def _log(msg: str) -> None:
    print(f"[etoro_bot] {msg}", flush=True)


def run(symbols: Optional[List[str]] = None) -> Dict:
    symbols = symbols or ecfg.SYMBOLS
    if not symbols:
        _log(
            "no symbols configured -- set ETORO_SYMBOLS (comma-separated tickers) in .env "
            "or as the ETORO_SYMBOLS GitHub Actions variable, or pass tickers on the "
            "command line. Nothing to do."
        )
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "account_mode": ecfg.ACCOUNT_MODE,
            "dry_run": ecfg.DRY_RUN,
            "timeframe": ecfg.TIMEFRAME,
            "error": "ETORO_SYMBOLS is empty",
            "results": [],
        }

    client = None
    pnl = None
    equity = None
    per_symbol_budget = None

    have_creds = bool(ecfg.API_KEY and ecfg.USER_KEY)
    if have_creds:
        try:
            client = EtoroClient(ecfg.API_KEY, ecfg.USER_KEY, ecfg.ACCOUNT_MODE)
            pnl = client.get_pnl()
            cash = client.available_cash(pnl)
            invested = sum((p.get("amount", 0) or 0) for p in (pnl.get("positions") or []))
            equity = cash + invested  # approx account size used purely for budgeting
            per_symbol_budget = equity / max(len(symbols), 1)
            _log(
                f"account={ecfg.ACCOUNT_MODE} equity~=${equity:,.2f} cash=${cash:,.2f} "
                f"budget/symbol=${per_symbol_budget:,.2f} dry_run={ecfg.DRY_RUN} "
                f"timeframe={ecfg.TIMEFRAME}"
            )
        except EtoroError as exc:
            _log(f"WARNING: could not read eToro account ({exc}); signals will be logged only.")
            client = None
    else:
        _log("No ETORO_API_KEY/ETORO_USER_KEY configured -- logging signals only, no account/order calls.")

    if not ecfg.DRY_RUN and ecfg.ACCOUNT_MODE == "real":
        _log("*** LIVE REAL-MONEY TRADING ENABLED (ETORO_ACCOUNT_MODE=real, ETORO_DRY_RUN=false) ***")

    results = []
    for i, symbol in enumerate(symbols, 1):
        try:
            df = fetch_data.fetch_history(symbol, ecfg.INTERVAL, ecfg.HISTORY_RANGE)
            if df is None or df.empty or len(df) < ecfg.SLOW_LEN + 2:
                _log(f"[{i}/{len(symbols)}] {symbol}: not enough data, skipping")
                results.append({"symbol": symbol, "action": "SKIPPED", "detail": "not enough data"})
                continue

            zones, buy, sell = indicators.cdc_action_zone(df["Close"], ecfg.FAST_LEN, ecfg.SLOW_LEN)
            last_date = df.index[-1].strftime("%Y-%m-%d")
            last_close = float(df["Close"].iloc[-1])
            is_buy = bool(buy[-1])
            is_sell = bool(sell[-1])

            rsi_blocked = False
            if is_buy and ecfg.USE_RSI_FILTER:
                last_rsi = float(indicators.rsi(df["Close"], ecfg.RSI_FILTER_PERIOD).iloc[-1])
                if last_rsi >= ecfg.RSI_MAX_BUY:
                    rsi_blocked = True

            action, detail = "none", ""
            instrument_id = None
            holding = None
            if client is not None and (is_buy or is_sell):
                instrument_id = client.search_instrument(symbol)
                holding = client.find_position(instrument_id, pnl) if instrument_id else None

            if is_buy and rsi_blocked:
                action, detail = "SKIPPED", f"RSI filter: RSI>={ecfg.RSI_MAX_BUY} (buy signal suppressed)"
            elif is_buy:
                if holding is not None:
                    action, detail = "HOLD", "already holding a position, buy signal ignored"
                elif client is None:
                    action = "BUY"
                    detail = f"[no account] would buy ~1/{len(symbols)} of equity @ ${last_close:.2f}"
                elif ecfg.DRY_RUN:
                    action = "BUY"
                    detail = f"[dry-run] would buy ~${per_symbol_budget:,.2f} of {symbol} @ ${last_close:.2f}"
                else:
                    budget = min(per_symbol_budget, client.available_cash(pnl))
                    if budget < 1:
                        action, detail = "SKIPPED", "insufficient cash"
                    else:
                        resp = client.open_buy(symbol, instrument_id, budget)
                        action = "BUY"
                        detail = f"bought ~${budget:,.2f} of {symbol} @ ${last_close:.2f} -> {resp}"
            elif is_sell:
                if holding is None:
                    action, detail = "none", "sell signal but no open position"
                elif ecfg.DRY_RUN:
                    action = "SELL"
                    detail = f"[dry-run] would fully close {symbol} position @ ${last_close:.2f}"
                else:
                    position_id = _field(holding, "positionID", "positionId", "PositionID", "id")
                    resp = client.close_position(position_id, instrument_id)
                    action = "SELL"
                    detail = f"closed {symbol} position @ ${last_close:.2f} -> {resp}"

            results.append({
                "symbol": symbol,
                "date": last_date,
                "zone": zones[-1],
                "close": last_close,
                "action": action,
                "detail": detail,
            })
            _log(f"[{i}/{len(symbols)}] {symbol} {last_date} zone={zones[-1]} -> {action} {detail}")
        except Exception as exc:  # noqa: BLE001
            _log(f"[{i}/{len(symbols)}] {symbol}: ERROR {exc}")
            results.append({"symbol": symbol, "action": "ERROR", "detail": str(exc)})
        time.sleep(0.2)  # be polite to Yahoo/eToro

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "account_mode": ecfg.ACCOUNT_MODE,
        "dry_run": ecfg.DRY_RUN,
        "timeframe": ecfg.TIMEFRAME,
        "results": results,
    }
    if redis_store.is_configured():
        try:
            redis_store.set_json(ecfg.REDIS_LOG_KEY, out)
            _log(f"wrote log to Redis key '{ecfg.REDIS_LOG_KEY}'")
        except Exception as exc:  # noqa: BLE001
            _log(f"WARNING: failed to write log to Redis ({exc})")
    else:
        _log("UPSTASH_REDIS_REST_URL/UPSTASH_REDIS_REST_TOKEN not configured -- skipping log persistence.")
    return out


def main(argv: List[str]) -> None:
    if "--dump-pnl" in argv:
        client = EtoroClient(ecfg.API_KEY, ecfg.USER_KEY, ecfg.ACCOUNT_MODE)
        print(json.dumps(client.get_pnl(), indent=2))
        return
    symbols = [a.upper() for a in argv if not a.startswith("--")]
    run(symbols or None)


if __name__ == "__main__":
    main(sys.argv[1:])
