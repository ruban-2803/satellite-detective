"""Where the readings come from: the recorded Quetzal-1 mission, or live SatNOGS frames."""
import json, os, re, sqlite3, threading, time
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
CACHE.mkdir(exist_ok=True)
if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))

SATNOGS = os.getenv("SATNOGS_URL", "https://db.satnogs.org").rstrip("/")
MAX_PAGES = int(os.getenv("SATNOGS_MAX_PAGES", "20"))
PROFILES = json.loads((ROOT / "profiles.json").read_text())
RECORDED = "quetzal1"
_lock = threading.RLock()
_tables = {}

# Radio-header bookkeeping, not satellite health.
SKIP = re.compile(r"(ssid|callsign|_call|ctl$|pid$|crc|checksum|header|sync|magic|reserved|padding|frame_?len|packet_?len|beacon_?id|hbit|hmac|xtea|rdp|ccsds|sequence|_port|grouping|process_id|necessary_for"
                  r"|^(source|destination|priority|type|length|time|timestamp|year|month|day|hour|minute|second)$)", re.I)
ROLES = [
    ("battery_voltage", r"(bat(?!ch)|vb).*(volt|_v\b|_v$|vbat)|vbat|volt.*bat|bus_?volt"),
    ("battery_temp", r"bat(?!ch).*temp|temp.*bat(?!ch)"),
    ("solar", r"(solar|panel|sun|pv|spv|charg).*(cur|volt|_i|_v|pow)|(cur|volt).*(solar|panel|pv)"),
    ("heater", r"heat"),
    ("radio", r"(tx|rx|radio|comm|uhf|vhf|rssi).*(cur|temp|pow|pwr|rssi)|rssi"),
    ("load", r"(cur|current|power|pwr|consum|load)"),
    ("temp", r"temp"),
    ("reset", r"(reset|reboot|boot)"),
]


class DataError(Exception):
    """A problem the user can act on; the text is shown on the page."""


def guess_role(key):
    return next((role for role, rx in ROLES if re.search(rx, key, re.I)), "")


def _get(url, params=None, token=False):
    headers = {"User-Agent": "satellite-detective (personal project)"}
    if token:
        headers["Authorization"] = f"Token {os.environ['SATNOGS_TOKEN']}"
    try:
        r = requests.get(url, params=params, headers=headers, timeout=40, allow_redirects=not token)
    except requests.RequestException as e:
        raise DataError(f"Could not reach SatNOGS ({type(e).__name__}).")
    if r.status_code in (401, 403):
        raise DataError("SatNOGS refused the key. Check the SATNOGS_TOKEN secret.")
    if r.status_code == 429:
        raise DataError("SatNOGS is limiting downloads for this satellite. Wait a while, or pick another one.")
    if not r.ok:
        raise DataError(f"SatNOGS answered with error {r.status_code}. Try again later.")
    try:
        return r.json()
    except ValueError:  # a redirect or an error page
        raise DataError("SatNOGS sent an answer this program does not understand. Try again later.")


def _decoder_class(name):
    from satnogsdecoders import decoder
    return getattr(decoder, name[:1].upper() + name[1:].lower(), None)


def satellites():
    """Recorded mission first, then every SatNOGS satellite this computer can decode."""
    out = [{"id": RECORDED, "name": "Quetzal-1 (recorded 2020)", "live": False}]
    path = CACHE / "satellites.json"
    note = ""
    try:
        if not path.exists() or time.time() - path.stat().st_mtime > 86400:
            rows, url, params = [], f"{SATNOGS}/api/satellites/", {"format": "json"}
            while url:
                page = _get(url, params)
                rows += page if isinstance(page, list) else page.get("results", [])
                url, params = (None if isinstance(page, list) else page.get("next")), None
            path.write_text(json.dumps(rows))
    except DataError as e:
        note = str(e)
    if path.exists():
        for s in json.loads(path.read_text()):
            names = [t.get("decoder", "") for t in s.get("telemetries") or []]
            names = [n for n in names if n and _decoder_class(n)]
            # SatNOGS blocks downloads for satellites breaking frequency rules.
            if s.get("status") == "in orbit" and names and s.get("norad_cat_id") and not s.get("is_frequency_violator"):
                out.append({"id": str(s["norad_cat_id"]), "name": s["name"], "live": True, "decoders": names})
    out[1:] = sorted(out[1:], key=lambda s: s["name"].lower())
    return out, note


def _db():
    con = sqlite3.connect(CACHE / "frames.sqlite", timeout=30)
    con.execute("create table if not exists frames(sat text, t text, frame text, primary key(sat, t, frame))")
    return con


def refresh(sat):
    """Fetch new frames, stopping at a page we have already stored. Returns how many were new."""
    if sat == RECORDED:
        return 0
    if not os.getenv("SATNOGS_TOKEN"):
        raise DataError("Live satellites need a free SatNOGS key. Add it to the repository secrets as SATNOGS_TOKEN.")
    new, url, params = 0, f"{SATNOGS}/api/telemetry/", {"satellite": sat, "format": "json"}
    con = _db()
    try:
        for _ in range(MAX_PAGES):
            page = _get(url, params, token=True)
            rows = page if isinstance(page, list) else page.get("results", [])
            before = con.total_changes
            con.executemany("insert or ignore into frames values(?,?,?)",
                            [(sat, r["timestamp"], r["frame"]) for r in rows if r.get("frame") and r.get("timestamp")])
            con.commit()
            added = con.total_changes - before
            new += added
            url, params = (page.get("next") if isinstance(page, dict) else None), None
            if url and SATNOGS.startswith("https:"):
                url = url.replace("http:", "https:", 1)  # never send the key unencrypted
            if not rows or not added or not url or urlparse(url).netloc != urlparse(SATNOGS).netloc:
                break
            time.sleep(1.5)  # be gentle with a volunteer-run service
    finally:
        con.close()
    if new:
        with _lock:
            _tables.pop(sat, None)
    return new


def _decode(sat, decoders):
    from satnogsdecoders import decoder
    con = _db()
    rows = con.execute("select t, frame from frames where sat=? order by t", (sat,)).fetchall()
    con.close()
    if not rows:
        raise DataError("No packets received for this satellite yet.")
    records, times = [], []
    for t, frame in rows:
        try:
            raw = bytes.fromhex(frame)
        except ValueError:
            continue
        for name in decoders:
            try:
                fields = decoder.get_fields(_decoder_class(name).from_bytes(raw))
            except Exception:
                continue  # not this packet type, or damaged in transit
            nums = {k: float(v) for k, v in fields.items()
                    if isinstance(v, (int, float)) and np.isfinite(v) and not SKIP.search(k)}
            if nums:
                records.append(nums)
                times.append(t)
                break
    if not records:
        raise DataError(f"Received {len(rows)} frames, but none could be decoded.")
    df = pd.DataFrame(records, index=pd.to_datetime(times, utc=True, format="ISO8601").tz_localize(None))
    return df.sort_index()


def table(sat):
    """All readings of one satellite: time index (UTC), one numeric column per signal."""
    with _lock:
        if sat not in _tables:
            if sat == RECORDED:
                df = pd.read_csv(ROOT / "data" / "quetzal1.csv.gz", index_col=0, parse_dates=True)
            else:
                info = next((s for s in satellites()[0] if s["id"] == sat), None)
                if not info:
                    raise DataError("That satellite is not in the list.")
                df = _decode(sat, info["decoders"])
            _tables[sat] = df
        return _tables[sat]


def signals(sat):
    """Signals with readable names. Ones that change come first."""
    df, known, out = table(sat), PROFILES.get(sat, {}).get("signals", {}), []
    for key in df.columns:
        s = df[key].dropna()
        if s.empty:
            continue
        p = known.get(key, {})
        out.append({"key": key, "label": p.get("label", key.replace("_", " ").strip().capitalize()),
                    "unit": p.get("unit", ""), "role": p.get("role", guess_role(key)),
                    "changes": bool(s.nunique() > 2 or "role" in p),
                    "latest": float(s.iloc[-1]), "latest_at": s.index[-1].isoformat()})
    order = {r: i for i, (r, _) in enumerate(ROLES)}
    if not known:
        out.sort(key=lambda s: (not s["changes"], order.get(s["role"], 99), s["label"]))
    return out
