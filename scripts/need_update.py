"""Tell GitHub Actions whether to rebuild: skip when the last full session is already on the site."""
import json
import os
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def last_session(now):
    """Date of the most recent finished NSE session (holidays aside)."""
    d = now.date()
    if now.weekday() >= 5 or (now.hour, now.minute) < (15, 45):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def main():
    now = datetime.now(IST)
    want = last_session(now)
    have, final = None, False
    try:
        with open(os.path.join(ROOT, "docs", "data.json")) as fh:
            meta = json.load(fh)["meta"]
        have, final = meta.get("as_of_iso"), meta.get("final", False)
    except Exception:
        pass
    # On an NSE holiday the newest session stays behind "want"; a rebuild then just
    # refreshes the same data, which is harmless.
    run = not (have == want and final) or os.environ.get("FORCE") == "true"
    market_open = now.weekday() < 5 and (9, 0) <= (now.hour, now.minute) < (16, 0)
    if market_open:
        # Yahoo's daily history is incomplete for many stocks while NSE is trading.
        run = False
        print("Market is open: Yahoo's data is incomplete until after the close. Skipping; runs after 4 PM will update.")
    print(f"now {now:%Y-%m-%d %H:%M} IST, last session {want}, site has {have} (final={final}), run={run}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as fh:
            fh.write(f"run={'true' if run else 'false'}\n")


if __name__ == "__main__":
    main()
