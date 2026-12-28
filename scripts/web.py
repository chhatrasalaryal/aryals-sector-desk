"""Polite downloads: one at a time, a short pause between them, and None instead of an error."""
import json
import os
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = "https://www.nseindia.com"
A = "https://nsearchives.nseindia.com"
_s = requests.Session()
_s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                   "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"})
_ready = False


def get(url, ref=None, tries=2):
    for i in range(tries):
        time.sleep(0.6 + 2 * i)
        try:
            r = _s.get(url, timeout=30, headers={"Referer": ref} if ref else None)
            if r.ok:
                return r.text
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
    print("did not load:", url)
    return None


def get_json(url, ref):
    global _ready
    if not _ready:              # NSE's data pages need the cookies a normal visit sets
        get(N + "/market-data/all-upcoming-issues-ipo")
        _ready = True
    t = get(url, ref)
    try:
        return json.loads(t) if t else None
    except ValueError:
        print("not data:", url)
        return None
