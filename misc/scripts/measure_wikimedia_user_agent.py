"""Does ``upload.wikimedia.org`` treat illustration's User-Agent forms differently? (#53)

A sustained, serial, polite fetch of Commons thumbnails under several User-Agent
forms, interleaved round-robin so time and the shared client address affect them
alike:

- ``old``: the URL-only form illustration sent before #51
  (``illustration/<v> (+<url>)``);
- ``default``: today's ``config.user_agent()`` with no operator contact
  (``illustration/<v> (<project url>) python-requests/<v>``);
- ``contact``: the same with an operator contact, as ``ILLUSTRATION_CONTACT`` sets
  it (pass ``--contact``; default: the project's issues page, so no personal
  address is sent);
- ``generic``: the bare ``python-requests/<v>`` a client gets by default, the form
  Wikimedia's User-Agent policy says it may block.

Each request fetches a different file (random Commons images, a standard
thumbnail width), so no request is a repeat of another; one request at a time,
``--pace`` seconds apart (default 1.0), and a 429's ``Retry-After`` is honoured
before the next request. Printed: per form, the status codes, the share of 429
and 403, the median and 90th percentile time, and the cache hits. Nothing is
written unless ``--csv`` names a file.

    python misc/scripts/measure_wikimedia_user_agent.py --rounds 50

Polite by construction: about ``4 * rounds`` thumbnail requests of a few tens of
kilobytes, plus one API call per 50 files. Do not raise the pace above one
request a second: the point is what a well-behaved deployment sees.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import random
import re
import statistics
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
API = "https://commons.wikimedia.org/w/api.php"
#: A standard thumbnail width (https://w.wiki/GHai); a non-standard one answers 400.
STANDARD_WIDTH = 330


def _config():
    """``illustration/config.py`` itself (it imports only the standard library), at the version ``pyproject.toml`` states."""
    spec = importlib.util.spec_from_file_location(
        "illustration_config", ROOT / "illustration" / "config.py"
    )
    config = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config)
    stated = re.search(
        r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M
    )
    if stated:  # an uninstalled checkout would otherwise say 0+unknown
        config.package_version = lambda: stated.group(1)
    return config


def user_agents(contact: str) -> dict[str, str]:
    """The forms compared, by name: today's two from ``config.user_agent()`` itself, the old one as #51 removed it."""
    config = _config()
    return {
        "old": f"illustration/{config.package_version()} (+{config.PROJECT_URL})",
        "default": config.user_agent(contact=None),
        "contact": config.user_agent(contact=contact),
        "generic": f"python-requests/{requests.__version__}",
    }


def thumbnails(
    count: int, *, width: int, agent: str, session: requests.Session
) -> list[str]:
    """``count`` thumbnail URLs of random Commons images wider than ``width`` (one API call per 50)."""
    urls: list[str] = []
    while len(urls) < count:
        params = {
            "action": "query",
            "format": "json",
            "generator": "random",
            "grnnamespace": 6,
            "grnlimit": 50,
            "prop": "imageinfo",
            "iiprop": "url|size|mime",
            "iiurlwidth": width,
        }
        r = session.get(API, params=params, headers={"User-Agent": agent}, timeout=30)
        r.raise_for_status()
        for page in r.json().get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            if (
                info.get("mime") in ("image/jpeg", "image/png")
                and info.get("width", 0) > width
                and info.get("thumburl")
            ):
                urls.append(info["thumburl"])
        time.sleep(1.0)
    return urls[:count]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rounds", type=int, default=50, help="requests per form")
    ap.add_argument(
        "--pace", type=float, default=1.0, help="seconds between requests (keep >= 1)"
    )
    ap.add_argument(
        "--contact",
        default="https://github.com/reeleehq/illustration/issues",
        help="the operator contact of the 'contact' form (never a personal address in a shared run)",
    )
    ap.add_argument("--csv", default=None, help="write every request's row here")
    ap.add_argument("--seed", type=int, default=53)
    ap.add_argument(
        "--fetch-width",
        type=int,
        default=None,
        help="fetch this standard width instead of the one the API rendered (asking the API for a thumbnail URL renders it, so the fetch is a cache hit; another width is a miss, which is where a throttle on rendering would show)",
    )
    a = ap.parse_args()
    if a.pace < 1.0:
        ap.error("--pace below 1 s is not polite")

    forms = user_agents(a.contact)
    names = list(forms)
    session = requests.Session()
    urls = thumbnails(
        a.rounds * len(names),
        width=STANDARD_WIDTH,
        agent=forms["default"],
        session=session,
    )
    rng = random.Random(a.seed)
    rows = []
    for i in range(a.rounds):
        order = names[:]
        rng.shuffle(order)  # no form always first in its round
        for j, name in enumerate(order):
            url = urls[i * len(names) + j]
            if a.fetch_width:
                url = url.replace(f"/{STANDARD_WIDTH}px-", f"/{a.fetch_width}px-")
            t0 = time.monotonic()
            try:
                r = session.get(url, headers={"User-Agent": forms[name]}, timeout=30)
                status, size, cache, retry = (
                    r.status_code,
                    len(r.content),
                    r.headers.get("x-cache-status", ""),
                    r.headers.get("retry-after"),
                )
            except requests.RequestException as e:
                status, size, cache, retry = f"error:{type(e).__name__}", 0, "", None
            rows.append(
                {
                    "round": i,
                    "form": name,
                    "status": status,
                    "seconds": round(time.monotonic() - t0, 3),
                    "bytes": size,
                    "cache": cache,
                    "retry_after": retry,
                }
            )
            wait = a.pace
            if status == 429 and retry and str(retry).isdigit():
                wait = max(wait, float(retry))
            time.sleep(wait)

    print(
        f"{len(rows)} requests, {a.rounds} per form, {a.pace} s apart, {a.fetch_width or STANDARD_WIDTH}px thumbnails of random Commons images"
    )
    print(
        f"{'form':8} {'statuses':32} {'429':>6} {'403':>6} {'median s':>9} {'p90 s':>7} {'cache hit':>9}"
    )
    for name in names:
        mine = [r for r in rows if r["form"] == name]
        statuses: dict[str, int] = {}
        for r in mine:
            statuses[str(r["status"])] = statuses.get(str(r["status"]), 0) + 1
        secs = sorted(r["seconds"] for r in mine)
        share = lambda code: sum(1 for r in mine if r["status"] == code) / len(mine)
        hits = sum(1 for r in mine if r["cache"].startswith("hit")) / len(mine)
        p90 = secs[int(0.9 * (len(secs) - 1))]
        misses = sorted(
            r["seconds"]
            for r in mine
            if not r["cache"].startswith("hit") and r["status"] == 200
        )
        miss = f"{statistics.median(misses):.3f} ({len(misses)})" if misses else "n/a"
        print(
            f"{name:8} {str(statuses):32} {share(429):6.2f} {share(403):6.2f} {statistics.median(secs):9.3f} {p90:7.3f} {hits:9.2f}   miss median {miss}"
        )
    for name, agent in forms.items():
        print(f"  {name}: {agent}")
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
