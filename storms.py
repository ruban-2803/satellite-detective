"""Solar storms. Every 3 hours NOAA's Kp index says how disturbed Earth's magnetic field is, from 0 to 9. A storm starts at 5."""
import json

import pandas as pd
import requests

import data

NOAA = "https://services.swpc.noaa.gov"  # free, no key
RECORDED = data.ROOT / "data" / "kp2020.txt"  # NOAA's list for the Quetzal-1 mission
STORM = 5
SLOT = pd.Timedelta(hours=3)


def _daily(text):
    """NOAA's daily list. The last 8 numbers of a line are the levels for the whole planet, one per 3 hours. Below 0 means missing."""
    out = {}
    for words in (line.split() for line in text.splitlines()):
        if len(words) > 11 and words[0].isdigit():
            day = pd.Timestamp("-".join(words[:3]))
            out |= {day + i * SLOT: float(v) for i, v in enumerate(words[-8:]) if float(v) >= 0}
    return out


def _saved():
    path = data.CACHE / "storms.json"
    try:
        return {k: {pd.Timestamp(t): v for t, v in d.items()} for k, d in json.loads(path.read_text()).items()}
    except (OSError, ValueError, AttributeError):
        return {"seen": {}, "ahead": {}}


def refresh():
    """Get the last 30 days and the forecast for the next 3. Older days stay saved. Returns what went wrong, if anything."""
    try:
        answers = [requests.get(NOAA + path, timeout=20) for path in ("/text/daily-geomagnetic-indices.txt", "/products/noaa-planetary-k-index-forecast.json")]
        if not all(r.ok for r in answers):
            raise ValueError("NOAA answered with an error")
        rows = [(pd.Timestamp(r["time_tag"]), float(r["kp"]), r["observed"]) for r in answers[1].json()]
        seen = _saved()["seen"] | _daily(answers[0].text) | {t: kp for t, kp, kind in rows if kind == "observed"}
        if not rows or not seen:
            raise ValueError("NOAA sent an empty list")
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        print(f"Storm levels could not be updated ({type(e).__name__}: {e})")
        return "The storm level could not be updated, so it may be out of date."
    oldest = data.utc_now().tz_localize(None) - pd.Timedelta(days=data.KEEP_DAYS)
    new = {"seen": {t: v for t, v in seen.items() if t >= oldest}, "ahead": {t: kp for t, kp, kind in rows if kind != "observed"}}
    (data.CACHE / "storms.json").write_text(json.dumps({k: {t.isoformat(): v for t, v in sorted(d.items())} for k, d in new.items()}))
    return ""


def _series(d):
    # Whole numbers, like NOAA's own storm scale: 4.67 counts as 5.
    return pd.Series(list(d.values()), index=pd.DatetimeIndex(list(d)), dtype=float).sort_index().round()


def seen():
    """Measured levels, one per 3 hours: the recorded mission and the recent months."""
    return _series(_daily(RECORDED.read_text()) | _saved()["seen"])


def ahead():
    """NOAA's estimate for the current 3 hours, and its forecast."""
    return _series(_saved()["ahead"])


def on_grid(step, grid):
    """The highest level in each time step, measured or forecast, for the chart."""
    both = ahead().to_dict() | seen().to_dict()
    hours = {t + pd.Timedelta(hours=h): v for t, v in both.items() for h in range(3)}
    return _series(hours).resample(step).max().reindex(grid)


def summary():
    """The level now and the highest one NOAA expects. None when nothing recent is known."""
    now = data.utc_now().tz_localize(None)
    both = _series(_saved()["ahead"] | _saved()["seen"])
    current, later = both[now - SLOT:now], both[now:]
    if current.empty:
        return None
    out = {"now": int(current.iloc[-1])}
    if len(later):
        # The first time it gets that high is the useful one.
        out |= {"next": int(later.max()), "next_at": int(later.idxmax().timestamp()), "until": int((later.index[-1] + SLOT).timestamp())}
    return out
