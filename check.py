#!/usr/bin/env python3
"""Pakistan website status checker. websites.json parh kar status.json banata hai."""
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SITES_FILE = os.environ.get("SITES_FILE", "websites.json")
STATUS_FILE = os.environ.get("STATUS_FILE", "status.json")
TIMEOUT = 15          # seconds
SLOW_AFTER = 5        # seconds
KEEP = 24 * 60 * 60   # 24 ghante ki history
CODES = {"up": "u", "slow": "s", "down": "d", "unknown": "?"}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-PK,en;q=0.9",
}


def check_once(url):
    """(status, http_code, milliseconds) wapas karta hai."""
    start = time.monotonic()
    ms = lambda: int((time.monotonic() - start) * 1000)
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            res.read(1024)
            status = "slow" if time.monotonic() - start > SLOW_AFTER else "up"
            return status, res.status, ms()
    except urllib.error.HTTPError as e:
        # 5xx = server kharab. 403/429 waghera = checker block hua, site down nahi.
        return ("down" if e.code >= 500 else "unknown"), e.code, ms()
    except urllib.error.URLError as e:
        # SSL masla ya timeout se yeh sabit nahi hota ke site band hai
        if isinstance(e.reason, (ssl.SSLError, TimeoutError)):
            return "unknown", 0, ms()
        return "down", 0, ms()
    except (TimeoutError, ssl.SSLError):
        return "unknown", 0, ms()
    except Exception:
        return "unknown", 0, ms()


def check(site):
    result = check_once(site["url"])
    if result[0] in ("down", "unknown"):  # ek baar dobara koshish
        time.sleep(3)
        result = check_once(site["url"])
    return site, result


def load_previous():
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            old = json.load(f)
        return old["times"], {s["id"]: s["history"] for s in old["sites"]}
    except (OSError, ValueError, KeyError, TypeError):
        return [], {}


def main():
    with open(SITES_FILE, encoding="utf-8") as f:
        sites = json.load(f)

    now = int(time.time())
    old_times, old_history = load_previous()
    keep = [i for i, t in enumerate(old_times) if now - t < KEEP]
    times = [old_times[i] for i in keep] + [now]

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(check, sites))

    out = []
    for site, (status, code, ms) in results:
        old = old_history.get(site["id"], "").rjust(len(old_times), "-")
        history = "".join(old[i] for i in keep) + CODES[status]
        good = history.count("u") + history.count("s")
        total = good + history.count("d")
        out.append({
            **site,
            "status": status,
            "http": code,
            "ms": ms,
            "uptime24h": round(good * 100 / total, 1) if total else None,
            "history": history,
        })

    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": now, "times": times, "sites": out}, f,
                  ensure_ascii=False, separators=(",", ":"))

    summary = {k: sum(s["status"] == k for s in out) for k in CODES}
    print(f"Checked {len(out)} sites: {summary}")


if __name__ == "__main__":
    main()
