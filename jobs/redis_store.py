"""Minimal Upstash Redis REST client (no extra pip dependency -- just
`requests`, already a hard dependency of this project).

Reuses the same UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN env vars
as the frontend's chart cache (frontend/api/_lib/chartData.js) so both
sides of the app share one Redis instance/config.

Uses Upstash's generic REST "command" endpoint (POST to the base URL with
a JSON array like ["SET", key, value]) rather than the path-based
/set/{key}/{value} form, since the latter has URL-encoding limits for
larger JSON payloads.
"""
import json
from typing import Any, Optional

import requests

from . import etoro_config as ecfg


class RedisError(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(ecfg.UPSTASH_REDIS_REST_URL and ecfg.UPSTASH_REDIS_REST_TOKEN)


def _command(*parts: str) -> Any:
    if not is_configured():
        raise RedisError("UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN are not set.")
    resp = requests.post(
        ecfg.UPSTASH_REDIS_REST_URL,
        headers={"Authorization": f"Bearer {ecfg.UPSTASH_REDIS_REST_TOKEN}"},
        json=list(parts),
        timeout=20,
    )
    resp.raise_for_status()
    return (resp.json() or {}).get("result")


def set_json(key: str, value: Any, ex: Optional[int] = None) -> None:
    """Store `value` (any JSON-serializable object) at `key`."""
    args = ["SET", key, json.dumps(value)]
    if ex:
        args += ["EX", str(ex)]
    _command(*args)


def get_json(key: str) -> Any:
    """Return the JSON-decoded value at `key`, or None if unset/missing."""
    raw = _command("GET", key)
    if raw is None:
        return None
    return json.loads(raw)
