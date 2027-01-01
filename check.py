#!/usr/bin/env python3
"""Pakistan website status checker. websites.json parh kar status.json banata hai."""
import json
import os
import random
import re
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SITES_FILE = os.environ.get("SITES_FILE", "websites.json")
STATUS_FILE = os.environ.get("STATUS_FILE", "status.json")
PROXIES_FILE = os.environ.get("PROXIES_FILE", "proxies.json")
PROXYSCRAPE_API = (
    "https://api.proxyscrape.com/v2/"
    "?request=displayproxies&protocol=http&country=PK&timeout=10000"
)
GEONODE_API = (
    "https://proxylist.geonode.com/api/proxy-list"
    "?country=PK&limit=30&page=1&sort_by=lastChecked&sort_type=desc"
)
FREEPROXYWORLD_URLS = (
    "https://www.freeproxy.world/?type=http&country=PK",
    "https://www.freeproxy.world/?type=https&country=PK",
)
GIMMEPROXY_API = (
    "https://gimmeproxy.com/api/getProxy"
    "?country=PK&protocol=http&supportsHttps=true"
)
TIMEOUT = 15            # seconds (direct check)
PROXY_TIMEOUT = 10      # seconds (fallback proxy check)
PROXY_PROBE_TIMEOUT = 6 # seconds (one-time live proxy filter)
PROXY_PROBE_MAX = 40    # max random proxies probed per run (keeps job fast)
PROXY_POOL_MAX = 10     # max random live proxies kept per run
PROXY_POOL_MIN = 5      # itne se kam zinda hon to hi remote sources call hon
PROXY_TRIES_PER_SITE = 3
SLOW_AFTER = 5          # seconds
KEEP = 24 * 60 * 60     # 24 ghante ki history
CODES = {"up": "u", "slow": "s", "down": "d", "unknown": "?"}
SSL_CTX = ssl.create_default_context()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-PK,en;q=0.9",
}


def check_once(url, proxy_url=None, timeout=TIMEOUT):
    """(status, http_code, milliseconds) wapas karta hai. TLS hamesha verify hota hai."""
    start = time.monotonic()
    ms = lambda: int((time.monotonic() - start) * 1000)
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        if proxy_url:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}),
                urllib.request.HTTPSHandler(context=SSL_CTX),
            )
            cm = opener.open(req, timeout=timeout)
        else:
            cm = urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX)
        with cm as res:
            res.read(1024)
            status = "slow" if time.monotonic() - start > SLOW_AFTER else "up"
            return status, res.status, ms()
    except urllib.error.HTTPError as e:
        # 5xx = server kharab. 403/429 waghera = checker block hua, site down nahi.
        # Cloudflare ka 503 aksar bot-challenge hota hai (site asal mein chal rahi hoti hai).
        server = (e.headers.get("Server") or "").lower() if e.headers else ""
        if e.code == 503 and "cloudflare" in server:
            return "unknown", e.code, ms()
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


def fetch_proxyscrape():
    """ProxyScrape ki official public PK HTTP API se fresh IPs laata hai (no HTML scraping)."""
    try:
        req = urllib.request.Request(PROXYSCRAPE_API, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8, context=SSL_CTX) as res:
            txt = res.read(32 * 1024).decode("utf-8", errors="ignore")
        out = []
        for line in txt.splitlines():
            line = line.strip()
            if ":" in line and line[0].isdigit():
                out.append(line if line.startswith("http") else f"http://{line}")
        return out
    except Exception:
        return []


def fetch_geonode():
    """GeoNode ki official public JSON API se fresh PK HTTP/HTTPS proxies laata hai."""
    try:
        req = urllib.request.Request(GEONODE_API, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8, context=SSL_CTX) as res:
            data = json.loads(res.read(128 * 1024).decode("utf-8", errors="ignore"))
        out = []
        for row in data.get("data", []):
            protos = row.get("protocols") or []
            if any(p in ("http", "https") for p in protos):
                ip, port = row.get("ip"), row.get("port")
                if ip and port:
                    out.append(f"http://{ip}:{port}")
        return out
    except Exception:
        return []


def fetch_freeproxyworld():
    """freeproxy.world ki plain public PK HTTP/HTTPS list se proxies laata hai (no bypass)."""
    out = []
    for u in FREEPROXYWORLD_URLS:
        try:
            req = urllib.request.Request(u, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=10, context=SSL_CTX) as res:
                html = res.read(300 * 1024).decode("utf-8", errors="ignore")
            rows = re.findall(
                r"<tr[^>]*>.*?(\b(?:\d{1,3}\.){3}\d{1,3}\b).*?port=\d+[^>]*>\s*(\d{2,5})\s*<",
                html, re.S | re.I,
            )
            for ip, port in rows:
                out.append(f"http://{ip}:{port}")
        except Exception:
            continue
    return out


def fetch_gimmeproxy():
    """GimmeProxy ki official public JSON API se ek fresh PK HTTPS-capable proxy laata hai."""
    try:
        req = urllib.request.Request(GIMMEPROXY_API, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8, context=SSL_CTX) as res:
            data = json.loads(res.read(16 * 1024).decode("utf-8", errors="ignore"))
        ip, port = data.get("ip"), data.get("port")
        if data.get("protocol") in ("http", "https") and ip and port:
            return [f"http://{ip}:{port}"]
        return []
    except Exception:
        return []


def load_local_proxies():
    """Local proxies.json se unique HTTP/HTTPS proxy URLs (network call nahi)."""
    urls = []
    try:
        with open(PROXIES_FILE, encoding="utf-8") as f:
            data = json.load(f)
        raw = data.get("proxies", data) if isinstance(data, dict) else data
        for item in raw:
            u = item["url"] if isinstance(item, dict) else str(item)
            u = u.strip()
            if u.startswith(("http://", "https://")) and u not in urls:
                urls.append(u)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return urls


def fetch_remote_proxies():
    """4 public sources parallel mein (sirf tab jab cache + local kaafi na hon)."""
    sources = (fetch_proxyscrape, fetch_geonode, fetch_freeproxyworld, fetch_gimmeproxy)
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        lists = list(pool.map(lambda fn: fn(), sources))
    urls = []
    for lst in lists:
        for u in lst:
            if u not in urls:
                urls.append(u)
    return urls


def load_proxies():
    """Local + saare remote sources (debug/testing ke liye)."""
    urls = load_local_proxies()
    for u in fetch_remote_proxies():
        if u not in urls:
            urls.append(u)
    return urls


def probe_proxy(proxy_url):
    """Quick strict-TLS health probe taake dead proxies per-site time zaya na karein."""
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}),
            urllib.request.HTTPSHandler(context=SSL_CTX),
        )
        req = urllib.request.Request("https://www.google.com/generate_204", headers=HEADERS)
        with opener.open(req, timeout=PROXY_PROBE_TIMEOUT) as res:
            return res.status in (200, 204)
    except Exception:
        return False


def probe_many(candidates, limit):
    """Max `limit` candidates parallel probe karke zinda wale wapas karta hai."""
    candidates = candidates[:limit]
    if not candidates:
        return []
    with ThreadPoolExecutor(max_workers=min(16, len(candidates))) as pool:
        flags = list(pool.map(probe_proxy, candidates))
    return [p for p, ok in zip(candidates, flags) if ok]


def pick_live_proxies(cached):
    """Tiered pool: (1) pichli run ke zinda proxies + local file, (2) kam hon to hi remote sources."""
    cached = [p for p in cached if isinstance(p, str) and p.startswith(("http://", "https://"))]
    local = [p for p in load_local_proxies() if p not in cached]
    random.shuffle(local)
    tier1 = cached + local
    alive = probe_many(tier1, PROXY_PROBE_MAX)
    if len(alive) < PROXY_POOL_MIN:
        seen = set(tier1)
        remote = [p for p in fetch_remote_proxies() if p not in seen]
        random.shuffle(remote)
        alive += probe_many(remote, PROXY_PROBE_MAX)
    random.shuffle(alive)
    return alive[:PROXY_POOL_MAX]


def fallback_with_proxies(site, live_proxies):
    """Randomly up to PROXY_TRIES_PER_SITE zinda proxies try karta hai. Sirf up/slow accept hota hai."""
    sample = random.sample(live_proxies, min(PROXY_TRIES_PER_SITE, len(live_proxies)))
    for p in sample:
        res = check_once(site["url"], proxy_url=p, timeout=PROXY_TIMEOUT)
        if res[0] in ("up", "slow"):
            return res
    return None


def load_previous():
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            old = json.load(f)
        return old["times"], {s["id"]: s["history"] for s in old["sites"]}, old.get("proxies") or []
    except (OSError, ValueError, KeyError, TypeError):
        return [], {}, []


def main():
    with open(SITES_FILE, encoding="utf-8") as f:
        sites = json.load(f)

    now = int(time.time())
    old_times, old_history, cached_proxies = load_previous()
    keep = [i for i, t in enumerate(old_times) if now - t < KEEP]
    times = [old_times[i] for i in keep] + [now]

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(check, sites))

    # Fallback: sirf failed/blocked sites ke liye. Pehle cache + local, kam hon to hi remote APIs.
    failed_idx = [i for i, (_, (st, _, _)) in enumerate(results) if st in ("down", "unknown")]
    live_proxies = []
    rescued = 0
    if failed_idx:
        live_proxies = pick_live_proxies(cached_proxies)
        if live_proxies:
            def retry_one(idx):
                site = results[idx][0]
                return idx, fallback_with_proxies(site, live_proxies)
            with ThreadPoolExecutor(max_workers=min(10, len(failed_idx))) as pool:
                for idx, res in pool.map(retry_one, failed_idx):
                    if res is not None:
                        results[idx] = (results[idx][0], res)
                        rescued += 1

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

    # Zinda proxies agli run ke liye cache (dubara fetch/probe kam karna pare)
    next_cache = live_proxies if live_proxies else [p for p in cached_proxies if isinstance(p, str)][:PROXY_POOL_MAX]
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated": now, "times": times, "sites": out, "proxies": next_cache}, f,
                  ensure_ascii=False, separators=(",", ":"))

    summary = {k: sum(s["status"] == k for s in out) for k in CODES}
    print(f"Checked {len(out)} sites: {summary} | failed_direct={len(failed_idx)}, proxy_alive={len(live_proxies)}, rescued={rescued}")


if __name__ == "__main__":
    main()
