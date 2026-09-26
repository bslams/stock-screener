"""Inspect and prune the Upstash Redis database.

The free Upstash tier caps the DB at 256 MB; once exceeded, *every* write
fails with "ERR DB capacity quota exceeded" (the bot log, the chart cache
and `jobs.performance` all stop persisting). The chart cache
(`chart:v1:*` / `chart:v2:*`) is by far the biggest consumer and is
disposable -- it is rebuilt from Yahoo on the next request.

Usage:
    python -m jobs.redis_cleanup                 # report usage by prefix
    python -m jobs.redis_cleanup --purge-charts  # delete all chart cache keys
    python -m jobs.redis_cleanup --purge PREFIX  # delete keys matching PREFIX*
"""
import sys
from collections import defaultdict
from typing import Dict, List

from . import redis_store


def _log(msg: str) -> None:
    print(f"[redis_cleanup] {msg}", flush=True)


def scan_all() -> List[str]:
    keys: List[str] = []
    cursor = "0"
    while True:
        cursor, batch = redis_store._command("SCAN", cursor, "COUNT", "500")
        keys.extend(batch)
        if cursor == "0":
            return keys


def _prefix(key: str) -> str:
    parts = key.split(":")
    return ":".join(parts[:2]) if len(parts) > 1 else key


def report(keys: List[str]) -> Dict[str, Dict]:
    groups: Dict[str, Dict] = defaultdict(lambda: {"count": 0, "bytes": 0})
    for key in keys:
        try:
            size = int(redis_store._command("MEMORY", "USAGE", key) or 0)
        except Exception:  # noqa: BLE001
            size = 0
        g = groups[_prefix(key)]
        g["count"] += 1
        g["bytes"] += size

    total = sum(g["bytes"] for g in groups.values())
    _log(f"{len(keys)} keys, ~{total / 1e6:.1f} MB of 256 MB quota")
    for prefix, g in sorted(groups.items(), key=lambda kv: -kv[1]["bytes"]):
        _log(
            f"  {prefix:<20} {g['count']:>5} keys  {g['bytes'] / 1e6:>8.1f} MB"
            f"  (avg {g['bytes'] / max(g['count'], 1) / 1e3:.0f} KB)"
        )
    return groups


def purge(keys: List[str], prefix: str) -> int:
    doomed = [k for k in keys if k.startswith(prefix)]
    if not doomed:
        _log(f"no keys matching '{prefix}*'")
        return 0
    for i in range(0, len(doomed), 50):
        redis_store._command("DEL", *doomed[i : i + 50])
    _log(f"deleted {len(doomed)} key(s) matching '{prefix}*'")
    return len(doomed)


def main(argv: List[str]) -> None:
    if not redis_store.is_configured():
        _log("UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN are not set.")
        sys.exit(1)

    keys = scan_all()

    if "--purge-charts" in argv:
        purge(keys, "chart:")
        keys = scan_all()
    elif "--purge" in argv:
        idx = argv.index("--purge")
        if idx + 1 >= len(argv):
            _log("--purge needs a key prefix, e.g. --purge chart:v1:")
            sys.exit(1)
        purge(keys, argv[idx + 1])
        keys = scan_all()

    report(keys)


if __name__ == "__main__":
    main(sys.argv[1:])
