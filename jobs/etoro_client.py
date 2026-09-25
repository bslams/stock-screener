"""Thin wrapper around eToro's public REST API (public-api.etoro.com).

Docs: https://api-portal.etoro.com/ (Authentication, Find Instrument ID,
Open/close market orders, Calculate Available Cash). Implements only what
the CDC Action Zone bot (jobs/etoro_bot.py) needs:

  - search_instrument(symbol) -> numeric instrumentId
  - get_pnl()                 -> raw account P&L payload (cash/positions)
  - available_cash(pnl)       -> USD cash available to open new positions
  - find_position(...)        -> the open position for an instrument, if any
  - open_buy(...)             -> market-buy `amount` USD of an instrument
  - close_position(...)       -> fully (or partially) close a position

NOTE on undocumented field names: eToro's public docs describe the P&L
endpoint's calculation *formulas* (credits, positions[i].amount,
positions[i].unrealizedPnL.pnL, ...) but don't publish a full schema for
field casing of position/instrument identifiers. `_field()` below tries
several common casings defensively; if eToro's actual response uses a
different key, `find_position`/`close_position` will need a small tweak --
run `python -m jobs.etoro_bot --dump-pnl` against your demo account first to
confirm the exact shape before enabling live trading.
"""
import uuid
from typing import Dict, List, Optional

import requests

from . import etoro_config as ecfg


class EtoroError(RuntimeError):
    pass


def _field(d: Dict, *keys):
    for k in keys:
        if k in d:
            return d[k]
    return None


class EtoroClient:
    def __init__(self, api_key: str, user_key: str, account_mode: str = "demo"):
        if not api_key or not user_key:
            raise EtoroError("ETORO_API_KEY / ETORO_USER_KEY are not set.")
        self.api_key = api_key
        self.user_key = user_key
        self.demo = account_mode.strip().lower() != "real"

    def _headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "x-user-key": self.user_key,
            "x-request-id": str(uuid.uuid4()),
            "Content-Type": "application/json",
        }

    def search_instrument(self, symbol: str) -> Optional[int]:
        resp = requests.get(
            f"{ecfg.API_BASE}/api/v1/market-data/search",
            headers=self._headers(),
            params={"internalSymbolFull": symbol},
            timeout=20,
        )
        resp.raise_for_status()
        items: List[Dict] = (resp.json() or {}).get("items") or []
        for item in items:
            if item.get("internalSymbolFull") == symbol:
                return _field(item, "instrumentId", "instrumentID", "InstrumentId")
        if items:
            return _field(items[0], "instrumentId", "instrumentID", "InstrumentId")
        return None

    def get_pnl(self) -> Dict:
        mode = "demo" if self.demo else "real"
        resp = requests.get(
            f"{ecfg.API_BASE}/api/v1/trading/info/{mode}/pnl",
            headers=self._headers(),
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json() or {}
        # eToro wraps the actual payload (positions/credit/orders/...) in a
        # "clientPortfolio" envelope; unwrap it so callers can use flat keys.
        return data.get("clientPortfolio", data)

    def available_cash(self, pnl: Optional[Dict] = None) -> float:
        pnl = pnl if pnl is not None else self.get_pnl()
        credits = _field(pnl, "credit", "credits") or 0
        orders_for_open = sum(
            (o.get("amount", 0) or 0)
            for o in (pnl.get("ordersForOpen") or [])
            if _field(o, "mirrorID", "mirrorId") in (0, None)
        )
        orders = sum((o.get("amount", 0) or 0) for o in (pnl.get("orders") or []))
        return float(credits) - (float(orders_for_open) + float(orders))

    def find_position(self, instrument_id, pnl: Optional[Dict] = None) -> Optional[Dict]:
        """Return the first open manual position matching `instrument_id`."""
        if instrument_id is None:
            return None
        pnl = pnl if pnl is not None else self.get_pnl()
        for pos in pnl.get("positions") or []:
            pos_instr = _field(pos, "instrumentID", "instrumentId", "InstrumentId")
            if pos_instr == instrument_id:
                return pos
        return None

    def open_buy(self, symbol: str, instrument_id: int, amount: float) -> Dict:
        path = (
            "/api/v2/trading/execution/demo/orders"
            if self.demo
            else "/api/v2/trading/execution/orders"
        )
        payload = {
            "action": "open",
            "transaction": "buy",
            "instrumentID": instrument_id,
            "orderType": "mkt",
            "leverage": 1,
            "amount": round(amount, 2),
            "orderCurrency": "usd",
        }
        resp = requests.post(
            f"{ecfg.API_BASE}{path}", headers=self._headers(), json=payload, timeout=20
        )
        resp.raise_for_status()
        return resp.json() or {}

    def close_position(self, position_id, instrument_id: int, units_to_deduct=None) -> Dict:
        base = (
            "/api/v1/trading/execution/demo/market-close-orders"
            if self.demo
            else "/api/v1/trading/execution/market-close-orders"
        )
        path = f"{base}/positions/{position_id}"
        payload = {"InstrumentId": instrument_id, "UnitsToDeduct": units_to_deduct}
        resp = requests.post(
            f"{ecfg.API_BASE}{path}", headers=self._headers(), json=payload, timeout=20
        )
        resp.raise_for_status()
        return resp.json() or {}
