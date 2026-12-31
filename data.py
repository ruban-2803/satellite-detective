"""Where the readings come from: the recorded Quetzal-1 mission, or live SatNOGS frames."""
import json, os, re, sqlite3, sys, threading, time
from importlib.metadata import version
from pathlib import Path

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
KEEP_DAYS = 200  # older packets are deleted, so the saved file and the build time stop growing
MAX_PAGES = int(os.getenv("SATNOGS_MAX_PAGES", "20"))  # for one satellite in one run
PAUSE = float(os.getenv("SATNOGS_PAUSE", "10.5"))  # seconds. SatNOGS allows 6 packet requests a minute
SLOT = "3h"  # one page (25 packets) from every slot is enough for the charts
RECORDED = "quetzal1"
_lock = threading.RLock()
_tables = {}
_next_request = 0.0
stop_at = float("inf")  # build.py sets a time after which no more packets are requested

# Radio-header bookkeeping, not satellite health.
SKIP = re.compile(r"(ssid|callsign|_call|ctl$|pid$|crc|checksum|header|sync|magic|reserved|padding|frame_?len|packet_?len|beacon_?id|hbit|hmac|xtea|rdp|ccsds|sequence|_port|grouping|process_id|necessary_for"
                  r"|^(source|destination|priority|type|length|time|timestamp|year|month|day|hour|minute|second)$)", re.I)
ROLES = [
    ("battery_voltage", r"(bat(?!ch)|vb).*(volt|_v\b|_v$|vbat)|vbat|volt.*bat|bus_?volt"),
    ("battery_temp", r"bat(?!ch).*temp|temp.*bat(?!ch)"),
    ("battery_charge", r"state_?of_?charge|(^|_)soc(_|$)|bat(?!ch).*(percent|level|capacity)"),
    # Satellites disagree on whether plus means charging, so this is not called battery_current. A person can say so in profiles.json.
    ("battery_flow", r"bat(?!ch).*(cur|amp)|(cur|amp).*bat(?!ch)"),
    ("solar", r"(solar|panel|sun|pv|spv|charg).*(cur|volt|_i|_v|pow)|(cur|volt).*(solar|panel|pv)"),
    ("heater", r"heat"),
    ("radio", r"(tx|rx|radio|comm|uhf|vhf|rssi).*(cur|temp|pow|pwr|rssi)|rssi"),
    ("load", r"(cur|current|power|pwr|consum|(?<!pay)load)"),
    ("temp", r"temp"),
    ("reset", r"(reset|reboot|boot)"),
]


class DataError(Exception):
    """A problem the user can act on; the text is shown on the page."""


def read_json(name):
    """Read a settings file. They are edited by hand, so say where the typo is."""
    try:
        return json.loads((ROOT / name).read_text())
    except ValueError as e:
        line = getattr(e, "lineno", 1)
        print(f"::error file={name},line={line}::{name} has a typo at or just before line {line}: {getattr(e, 'msg', e)}. Often it is a missing or extra comma. The old site stays online.")
        sys.exit(1)


PROFILES = read_json("profiles.json")


def guess_role(key):
    return next((role for role, rx in ROLES if re.search(rx, key, re.I)), "")


def _get(url, params=None, token=False):
    """One request to SatNOGS. Packet requests (the ones with a token) keep to its limit of 6 a minute."""
    global _next_request
    headers = {"User-Agent": "satellite-detective (personal project)"}
    if token:
        headers["Authorization"] = f"Token {os.environ['SATNOGS_TOKEN']}"
    for last_try in (False, True):
        if token:
            time.sleep(max(0, _next_request - time.monotonic()))
            _next_request = time.monotonic() + PAUSE
        try:
            r = requests.get(url, params=params, headers=headers, timeout=40, allow_redirects=not token)
        except requests.RequestException as e:
            raise DataError(f"Could not reach SatNOGS ({type(e).__name__}).")
        if r.status_code != 429 or last_try:
            break
        wait = r.headers.get("Retry-After", "")
        time.sleep(min(int(wait) if wait.isdigit() else 60, 120))
    if r.status_code in (401, 403):
        raise DataError("SatNOGS refused the key. Check the SATNOGS_TOKEN secret.")
    if r.status_code == 429:
        raise DataError("SatNOGS is limiting downloads right now. The next update tries again.")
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
    con.execute("pragma synchronous=off")  # much faster, and safe enough for packets that can be downloaded again
    con.execute("create table if not exists frames(sat text, t text, frame text, fields text, primary key(sat, t, frame))")
    con.execute("create table if not exists decoded(sat text primary key, by text)")  # which decoder made `fields`
    con.execute("create table if not exists todo(sat text, first text, last text)")  # periods still to download
    con.execute("create table if not exists checked(sat text primary key, upto text)")
    return con


def utc_now():
    return pd.Timestamp.now("UTC").floor("s")


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def packets(sat, first, last):
    """One page: the newest packets in this period, at most 25."""
    page = _get(f"{SATNOGS}/api/telemetry/", {"satellite": sat, "format": "json", "start": _iso(first), "end": _iso(last)}, token=True)
    rows = page if isinstance(page, list) else page.get("results") or []
    return [(sat, r["timestamp"], r["frame"]) for r in rows if r.get("frame") and r.get("timestamp")]


def refresh(sat, days=90, pages=None):
    """Download new packets first, then older ones until `days` of history are saved. Returns how many were new.
    What does not fit in one run is remembered and continued in the next."""
    if sat == RECORDED:
        return 0
    if not os.getenv("SATNOGS_TOKEN"):
        raise DataError("Live satellites need a free SatNOGS key. Add it to the repository secrets as SATNOGS_TOKEN.")
    now, con, new = utc_now(), _db(), 0
    try:
        done = con.execute("select upto from checked where sat=?", (sat,)).fetchone()
        # Overlap a little, because some stations upload their packets late.
        first = pd.Timestamp(done[0]) - pd.Timedelta(SLOT) if done else now - pd.Timedelta(days=days)
        con.execute("insert into todo values(?,?,?)", (sat, _iso(first), _iso(now)))
        con.execute("insert or replace into checked values(?,?)", (sat, _iso(now)))
        con.commit()
        for _ in range(pages or MAX_PAGES):
            if time.monotonic() > stop_at:
                break
            job = con.execute("select rowid, first, last from todo where sat=? order by last desc", (sat,)).fetchone()
            if not job:
                break
            row, first, last = job[0], pd.Timestamp(job[1]), pd.Timestamp(job[2])
            rows = packets(sat, first, last)
            before = con.total_changes
            con.executemany("insert or ignore into frames(sat, t, frame) values(?,?,?)", rows)
            new += con.total_changes - before
            # A page can stop in the middle of a slot. The rest of that slot is skipped.
            left = min(pd.Timestamp(t) for _, t, _ in rows).floor(SLOT) - pd.Timedelta(seconds=1) if rows else first
            if left <= first:
                con.execute("delete from todo where rowid=?", (row,))
            else:
                con.execute("update todo set last=? where rowid=?", (_iso(left), row))
            con.commit()
        con.execute("delete from frames where sat=? and t<?", (sat, _iso(now - pd.Timedelta(days=KEEP_DAYS))))
        con.commit()
        return new
    finally:
        con.close()
        with _lock:
            _tables.pop(sat, None)


def _decode(sat, decoders):
    """All saved packets as a table. Decoding is slow, so each packet is decoded once and the result is saved."""
    from satnogsdecoders import decoder
    con = _db()
    try:
        by = f"{version('satnogs-decoders')} {','.join(decoders)}"
        if con.execute("select by from decoded where sat=?", (sat,)).fetchone() != (by,):  # new decoders may read more
            con.execute("update frames set fields=null where sat=?", (sat,))
            con.execute("insert or replace into decoded values(?,?)", (sat, by))
        fresh = []
        for row, frame in con.execute("select rowid, frame from frames where sat=? and fields is null", (sat,)):
            nums = {}
            for name in decoders:
                try:
                    found = decoder.get_fields(_decoder_class(name).from_bytes(bytes.fromhex(frame)))
                except Exception:
                    continue  # not this packet type, or damaged in transit
                nums = {k: float(v) for k, v in found.items() if isinstance(v, (int, float)) and np.isfinite(v)}
                if any(not SKIP.search(k) for k in nums):
                    break
            fresh.append((json.dumps(nums), row))
        con.executemany("update frames set fields=? where rowid=?", fresh)
        con.commit()
        rows = con.execute("select t, fields from frames where sat=? order by t", (sat,)).fetchall()
    finally:
        con.close()
    if not rows:
        raise DataError("No packets received for this satellite yet.")
    good = [(t, nums) for t, text in rows if (nums := {k: v for k, v in json.loads(text).items() if not SKIP.search(k)})]
    if not good:
        raise DataError(f"Received {len(rows)} packets, but none could be decoded.")
    df = pd.DataFrame([n for _, n in good], index=pd.to_datetime([t for t, _ in good], utc=True, format="ISO8601").tz_localize(None))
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
                    raise DataError("SatNOGS does not list this number as an active satellite that can be decoded.")
                df = _decode(sat, info["decoders"])
                for key, p in PROFILES.get(sat, {}).get("signals", {}).items():  # some satellites send coded values, such as volts times 2048
                    if key in df and ("scale" in p or "offset" in p):
                        df[key] = df[key] * p.get("scale", 1) + p.get("offset", 0)
            _tables[sat] = df
        return _tables[sat]


def is_counter(s):
    """Uptime, packet numbers and the like only go up, so forecasting them says nothing about health."""
    steps = s.resample("1h").median().dropna().diff()
    steps = steps[steps != 0].dropna()
    return bool(len(steps) >= 6 and (steps > 0).mean() > 0.95)


def signals(sat):
    """Signals with readable names. For live satellites, the ones named in profiles.json come first, then ones that change, and counters last."""
    df, known, out = table(sat), PROFILES.get(sat, {}).get("signals", {}), []
    for key in df.columns:
        s = df[key].dropna()
        if s.empty:
            continue
        p = known.get(key, {})
        out.append({"key": key, "label": p.get("label", key.replace("_", " ").strip().capitalize()),
                    "unit": p.get("unit", ""), "role": p.get("role", guess_role(key)),
                    "changes": bool(s.nunique() > 2 or "role" in p), "counter": "role" not in p and is_counter(s),
                    "latest": float(s.iloc[-1]), "latest_at": s.index[-1].isoformat()})
    order = {r: i for i, (r, _) in enumerate(ROLES)}
    if sat != RECORDED:
        out.sort(key=lambda s: (s["key"] not in known, not s["changes"], s["counter"], order.get(s["role"], 99), s["label"]))
    return out
