"""Quick checks with stand-ins for SatNOGS and the AI models, so no keys or downloads are needed: python tests.py"""
import contextlib, io, json, os, shutil, tempfile, types
from pathlib import Path

os.environ.update(FORECAST_MODEL="none", HF_TOKEN="", GROQ_API_KEY="", LLM_KEY="", SATNOGS_TOKEN="secret-key")

import numpy as np
import pandas as pd
from satnogsdecoders import decoder

import data
import ai
import build
import notify
import scout
import score
import storms

TMP = Path(tempfile.mkdtemp())
REAL_NOW = pd.Timestamp.now("UTC").floor("s")
SAT = {"status": "in orbit", "telemetries": [{"decoder": "test"}], "is_frequency_violator": False}


class Clock:
    """Time that only moves when the code waits."""
    def __init__(self):
        self.t = 0.0

    def sleep(self, seconds):
        self.t += seconds

    monotonic = lambda self: self.t
    time = lambda self: REAL_NOW.timestamp() + self.t


class Reply:
    def __init__(self, status, body=None, headers=None, text=""):
        self.status_code, self.body, self.headers, self.ok, self.text = status, body, headers or {}, status < 400, text

    def json(self):
        if self.body is None:
            raise ValueError
        return self.body


def noaa(now, storms_at=(), ahead=3.67):
    """NOAA's two answers: a list of the last 30 days, and recent levels with a forecast. Level 2.33, and 4.67 (a storm) at the given times."""
    now, line = now.tz_localize(None).floor("3h"), "{:%Y %m %d}    10  3 2 2 2 2 2 2 2    12 -1-1-1-1-1-1-1-1    11 " 
    level = lambda t: 4.67 if t in [pd.Timestamp(s).tz_localize(None).floor("3h") for s in storms_at] else 2.33
    days = [line.format(d) + "".join(f"{level(t) if t < now else -1:8.2f}" for t in pd.date_range(d, periods=8, freq="3h")) for d in pd.date_range(end=now.floor("1D"), periods=30)]
    rows = [{"time_tag": t.isoformat(), "kp": level(t) if t <= now else ahead, "observed": "observed" if t < now else "estimated" if t == now else "predicted"}
            for t in pd.date_range(now - pd.Timedelta(days=7), now + pd.Timedelta(days=3), freq="3h")]
    return "\n".join([":Product: Daily Geomagnetic Data", "#  Date   A  K-indices", *days]), rows


class Satnogs:
    """Behaves like db.satnogs.org: 25 packets a page, newest first, and a refusal after 6 requests in a minute. Also answers for NOAA."""
    def __init__(self, sats):
        self.sats, self.asked, self.refused, self.down, self.storms_at = sats, [], 0, False, ()

    def get(self, url, params=None, headers=None, timeout=None, allow_redirects=True):
        if self.down:
            raise data.requests.ConnectionError("down")
        if url.startswith(storms.NOAA):
            assert not headers, "NOAA needs no key"
            text, rows = noaa(data.utc_now(), self.storms_at)
            return Reply(200, rows, text=text)
        if "/satellites/" in url:
            return Reply(200, [{**SAT, "norad_cat_id": int(k), "name": f"Sat {k}"} for k in self.sats]
                         + [{**SAT, "norad_cat_id": 900, "name": "Gone", "status": "re-entered"}, {**SAT, "norad_cat_id": 901, "name": "Violator", "is_frequency_violator": True}])
        assert headers["Authorization"] == "Token secret-key" and url.startswith("https:")
        now = data.time.monotonic()
        recent = [t for t in self.asked if t > now - 60]
        if len(recent) >= 6:
            self.refused += 1
            return Reply(429, {}, {"Retry-After": str(int(60 - now + recent[0]) + 1)})
        self.asked.append(now)
        t = self.sats.get(params["satellite"], pd.DatetimeIndex([], tz="UTC"))
        t = t[(t >= pd.Timestamp(params["start"])) & (t <= min(pd.Timestamp(params["end"]), data.utc_now()))][-25:][::-1]
        return Reply(200, {"next": None, "results": [{"timestamp": x.isoformat().replace("+00:00", "Z"), "frame": f"{int(x.timestamp()):x}"} for x in t]})


@contextlib.contextmanager
def world(sats, now=REAL_NOW):
    """A clean cache, a fake clock and a fake SatNOGS."""
    keep = data.CACHE, data.time, data.utc_now, data.requests.get, data._decoder_class, decoder.get_fields, build.time
    shutil.rmtree(TMP, ignore_errors=True)
    TMP.mkdir()
    build.SITE, build.CASES, build.KEPT, build.NEW, build.MARKED = (TMP / n for n in ("site", "cases.json", "kept.json", "new.json", "marks.json"))
    server, clock = Satnogs(sats), Clock()
    data.CACHE, score.SCORES, data.time, build.time = TMP, TMP / "scores.json", clock, clock
    server.now, data.utc_now = now, lambda: server.now + pd.Timedelta(seconds=int(clock.t))
    data.requests.get, data._decoder_class, decoder.get_fields = server.get, lambda name: Decoder, fields
    data._tables.clear(), ai.forecast.cache_clear()
    try:
        yield server, clock
    finally:
        data.CACHE, data.time, data.utc_now, data.requests.get, data._decoder_class, decoder.get_fields, build.time = keep
        data._next_request, data.stop_at = 0.0, float("inf")
        data._tables.clear(), ai.forecast.cache_clear()


class Decoder:
    calls = 0

    @staticmethod
    def from_bytes(raw):
        Decoder.calls += 1
        if raw == b"\xff":
            raise ValueError("damaged")
        return int.from_bytes(raw, "big")


def fields(t):
    """Readings at a time: daily waves, and a battery that drops in the last 12 hours."""
    wave, low = np.sin(t / 86400 * 2 * np.pi), t > REAL_NOW.timestamp() - 12 * 3600
    return {"batt_volt": (6.5 if low else 8) + .1 * wave + .001 * (t % 7), "panel_current": 100 + 50 * wave + t % 5, "batt_temp": 10 + 5 * wave + .1 * (t % 3),
            "uptime": t - 1.6e9, "callsign": 5}


def packets(per_day, days=100, end=REAL_NOW):
    return pd.date_range(end=end, periods=int(per_day * days), freq=pd.Timedelta(days=1) / per_day)


def quiet(f, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = f(*args)
    return result, out.getvalue()


def page(sat):
    return json.loads((build.SITE / "data" / f"{sat}.json").read_text())


# ---------- downloading ----------

def test_busy_satellite_fills_90_days_without_breaking_the_limit():
    with world({"1": packets(1500)}) as (server, clock):
        runs = 0
        while runs < 60:
            data.refresh("1", 90)
            runs += 1
            if not data._db().execute("select 1 from todo").fetchone():
                break
            server.now += pd.Timedelta(hours=9) - pd.Timedelta(seconds=int(clock.t) % 3600)
        t = pd.to_datetime([r[0] for r in data._db().execute("select t from frames")], format="ISO8601")
        slots = pd.Series(1, t).resample("3h").count()
        assert server.refused == 0, "went over 6 requests a minute"
        assert (slots > 0).all() and len(slots) >= 90 * 8, "there are holes in the history"
        assert runs < 60 and max(slots) <= 60, "downloaded far more than one page a slot"


def test_history_continues_after_an_interruption():
    with world({"1": packets(1500)}) as (server, clock):
        data.refresh("1", 90, pages=5)
        server.now += pd.Timedelta(days=6)  # a long outage on our side
        server.sats["1"] = packets(1500, end=server.now)
        for _ in range(40):
            data.refresh("1", 90)
        t = pd.to_datetime([r[0] for r in data._db().execute("select t from frames")], format="ISO8601")
        assert (pd.Series(1, t).resample("3h").count() > 0).all()


def test_quiet_satellite_needs_few_requests():
    with world({"1": packets(4)}) as (server, clock):
        data.refresh("1", 90)
        first = len(server.asked)
        data.refresh("1", 90)
        assert first <= 16 and len(server.asked) - first <= 2


def test_waits_when_told_to_and_reports_problems():
    with world({"1": packets(100)}) as (server, clock):
        server.asked = [0.0] * 6  # someone else used up this minute
        assert data.refresh("1", 90) > 0 and server.refused >= 1
        assert len(data.table("1")) > 0
        server.down = True
        try:
            data.refresh("1", 90)
            assert False, "should have raised"
        except data.DataError as e:
            assert "Could not reach" in str(e) and "secret" not in str(e)
        assert len(data.table("1")) > 0, "saved packets must stay usable"
        data.requests.get = lambda *args, **kwargs: Reply(200)
        try:
            data.refresh("1", 90)
            assert False, "should have raised"
        except data.DataError as e:
            assert "does not understand" in str(e)


def test_packets_are_decoded_once_and_old_ones_deleted():
    with world({"1": packets(20)}) as (server, clock):
        data.refresh("1", 90)
        con = data._db()
        con.execute("insert into frames(sat, t, frame) values('1', ?, 'ff')", (data._iso(server.now),))
        con.execute("insert into frames(sat, t, frame) values('1', ?, 'not hex')", (data._iso(server.now),))
        con.commit()
        Decoder.calls = 0
        n = len(data.table("1"))
        assert n > 0 and Decoder.calls == n + 1, "damaged packets must be left out"
        data._tables.clear()
        assert len(data.table("1")) == n and Decoder.calls == n + 1, "decoded twice"
        con.execute("update decoded set by='older version'")
        con.commit()
        con.close()
        data._tables.clear()
        assert len(data.table("1")) == n and Decoder.calls == 2 * (n + 1)
        server.now += pd.Timedelta(days=data.KEEP_DAYS + 95)
        data.refresh("1", 90)
        assert data._db().execute("select count(*) from frames").fetchone() == (0,)


# ---------- building ----------

def test_live_satellites_build_and_problems_stay_small():
    with world({"1": packets(100), "2": packets(6), "3": packets(100, days=1)}) as (server, clock):
        build.CONFIG = {**build.CONFIG, "days_before_events": 0, "satellites": [{"id": 1, "name": "One"}, {"id": "2"}, {"id": "3", "name": "New"}, {"id": 99, "name": "Unknown"},
                                                       {"id": "NORAD-ID", "name": "Example"}, {"name": "No id"}, {"id": 1, "name": "Twice"}, {"id": 4, "step": "2h"}, "text"]}
        (_, log) = quiet(build.main)
        index = json.loads((build.SITE / "data" / "index.json").read_text())
        assert [s["name"] for s in index["satellites"]] == ["One", "2", "New"], index
        assert [f["name"] for f in index["failed"]] == ["Example", "No id", "Twice", "4", "Entry 9", "Unknown"], index["failed"]
        assert server.refused == 0 and clock.t < 17 * 60
        one = page(1)
        assert one["live"] and one["moments"][0]["forecasts"]["batt_volt"]["case"]["verdict"]["cause"]
        assert "uptime" not in one["forecast"] and "callsign" not in [s["key"] for s in one["signals"]]
        assert "yet" in page(3)["moments"][0]["forecasts"]["batt_volt"]["problem"]
        assert index["storm"]["now"] == 2 and index["storm"]["next"] == 4 and index["storm_note"] == ""
        assert len(one["storm"]) == one["count"] and one["storm"][-1] == 4 and one["storm"][one["storm_ahead"] - 1] == 2
        assert one["start"] + one["storm_ahead"] * one["step"] == REAL_NOW.floor("3h").timestamp(), "everything before the current 3 hours is measured"
        new = json.loads(build.NEW.read_text())
        assert "One: batt volt read" in notify.message(new)
        build.MARKED.write_text(json.dumps({new[0]["id"]: "False alarm"}))
        quiet(build.main)
        scores = json.loads((build.SITE / "data" / "score.json").read_text())
        assert json.loads(build.NEW.read_text()) == [], "the same event must not be reported twice"
        assert [c["mark"] for c in scores["cases"] if c["id"] == new[0]["id"]] == ["false alarm"] and scores["problem"] == ""
        server.down, saved = True, page(1)["packets"]
        quiet(build.main)
        assert "Could not reach" in page(1)["note"] and page(1)["packets"] == saved
        index = json.loads((build.SITE / "data" / "index.json").read_text())
        assert "could not be updated" in index["storm_note"] and index["storm"]["now"] == 2, "saved storm levels must stay usable"


def test_no_events_from_a_short_history():
    with world({"1": packets(100)}) as (server, clock):
        build.CONFIG = {**build.CONFIG, "days_before_events": 30, "satellites": [{"id": 1, "name": "One"}]}
        quiet(build.main)
        volt = page(1)["moments"][0]["forecasts"]["batt_volt"]
        assert page(1)["young"]["need"] == 30 and page(1)["young"]["days"] < 30
        assert len(volt["odd"]) > 3 and volt["event"] is None and volt["case"] is None and json.loads(build.NEW.read_text()) == []


def test_when_a_saved_case_is_solved_again():
    event = {"start": pd.Timestamp("2020-06-07T12:00"), "actual": 1.0, "expected": 2.0}
    keep, calls = (ai.investigate, ai.LLM_KEY), []
    def investigate(*args):
        calls.append(bool(ai.LLM_KEY))
        yield {"type": "start", "by": "m"}
        yield {"type": "verdict", "ai": bool(ai.LLM_KEY), "tokens": 1, "cause": "New"}
    try:
        ai.investigate = investigate
        for by_ai, rules, key, left, again in [(True, ai.RULES, "k", 3, False), (True, 1, "k", 3, True), (True, 1, None, 3, False), (True, 1, "k", 0, False),
                                               (False, ai.RULES, "k", 3, True), (False, ai.RULES, None, 3, False), (False, 1, None, 3, True), (False, ai.RULES, "k", 0, False)]:
            ai.LLM_KEY, saved = key, {"q|x|2020-06-07T12:00:00": {"ai": by_ai, "rules": rules, "verdict": {"cause": "Old"}}}
            case, _ = quiet(build.solve, "q", "x", event, "3h", saved, {"left": left})
            assert (case["verdict"]["cause"] == "New") == again, (by_ai, rules, key, left)
    finally:
        ai.investigate, ai.LLM_KEY = keep


def test_real_signal_names_get_the_right_role():
    for key, role in {"beacon_payload_batt_a_voltage": "battery_voltage", "beacon_payload_batt_a_state_of_charge": "battery_charge", "beacon_payload_batt_a_current": "battery_flow",
                      "beacon_payload_batt_b_temp": "battery_temp", "beacon_payload_power_consumption": "load", "beacon_payload_mode": "", "psu_pv_in_amp1": "solar",
                      "solar_cell_input_voltage_x": "solar", "psu_bat_volt": "battery_voltage"}.items():
        assert data.guess_role(key) == role, (key, data.guess_role(key))


def test_names_units_and_conversions_from_the_profile():
    data.PROFILES["1"] = {"signals": {"batt_temp": {"label": "Battery temperature", "unit": "°C", "role": "battery_temp", "scale": 0.5, "offset": -273.15}}}
    try:
        with world({"1": packets(100)}) as (server, clock):
            data.refresh("1", 90, pages=3)
            raw = data._decode("1", ["test"])["batt_temp"]
            assert np.allclose(data.table("1")["batt_temp"], raw * 0.5 - 273.15)
            first, *others = data.signals("1")
            assert (first["label"], first["unit"]) == ("Battery temperature", "°C") and others[-1]["key"] == "uptime"
    finally:
        del data.PROFILES["1"]


def test_forecast_covers_different_parts_of_the_satellite():
    names = [("v1", "battery_voltage"), ("v2", "battery_voltage"), ("s1", "solar"), ("s2", "solar"), ("s3", "solar"), ("s4", "solar"), ("t1", "temp"), ("x", ""), ("r", "reset")]
    signals = [{"key": k, "role": r, "changes": True, "counter": False} for k, r in names]
    assert build.pick_forecast_signals({"id": "1"}, signals) == ["v1", "s1", "t1", "v2", "s2", "s3"]


def test_typos_in_settings_are_explained():
    keep, data.ROOT = data.ROOT, TMP
    try:
        (TMP / "watchlist.json").write_text('{\n "satellites": [\n  {"id": 1}\n  {"id": 2}\n ]\n}')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            try:
                data.read_json("watchlist.json")
                assert False, "should have stopped"
            except SystemExit:
                pass
        assert "line=4" in out.getvalue() and "watchlist.json has a typo" in out.getvalue()
    finally:
        data.ROOT = keep
    build.MARKED = TMP / "marks.json"
    build.MARKED.write_text('{"a": "right",}')
    assert build.read_marks()[0] == {} and "could not be read" in build.read_marks()[1]
    build.MARKED.write_text('{"a": "rihgt"}')
    assert "Not understood" in build.read_marks()[1]


def test_scout_ranks_by_days_heard():
    burst = pd.date_range(end=REAL_NOW, periods=60, freq="10s")  # one busy pass, never heard before
    with world({"5": packets(100), "1": packets(100), "2": burst, "3": packets(100, end=REAL_NOW - pd.Timedelta(days=5)), "4": packets(1)}) as (server, clock):
        real = data._decode
        def decode(sat, decoders):  # packets arrive, but the decoder cannot read them
            if sat == "5":
                raise data.DataError("Received 41 packets, but none could be decoded.")
            return real(sat, decoders)
        data._decode = decode
        try:
            _, out = quiet(scout.main)
        finally:
            data._decode = real
        table = [r.split(" | ") for r in out.splitlines() if r.startswith("| ") and "NORAD" not in r]
        assert {r[0] for r in table} == {"| 1", "| 4"} and table[0][2] == "7", out
        assert "uptime" not in out.lower() and '{ "id": "1", "name": "Sat 1" }' in out and server.refused == 0


# ---------- forecasting ----------

def test_failed_forecast_uses_the_simple_average():
    def broken(*args, **kwargs):
        raise ValueError("test")
    ai._pipe = types.SimpleNamespace(predict_df=broken)
    ai.forecast.cache_clear()
    try:
        f, _ = quiet(ai.forecast, "quetzal1", "battery_voltage", "2020-09-10T12:00", "3h", 48, 0)
    finally:
        ai._pipe = None
        ai.forecast.cache_clear()
    assert f["by"] == "Simple average, not AI" and "ValueError" in f["why"] and len(f["ahead"]) == 16


def test_score_tells_better_from_worse():
    series = data.table("quetzal1")["battery_voltage"].dropna()
    real, truth = ai._predict, ai.grid(series, "3h", series.index[0], series.index[-1])
    def oracle(pipe, past, n, step, off=0):
        mid = truth.reindex(pd.date_range(past.index[-1], periods=n + 1, freq=step)[1:]) + off
        return pd.DataFrame({"low": mid - .01, "mid": mid, "high": mid + .01})
    try:
        ai._predict = oracle
        good, periods = score.compare(None, series, "3h", 16, 1.5)
        ai._predict = lambda *args: oracle(*args, off=5)
        bad, _ = score.compare(None, series, "3h", 16, 1.5)
    finally:
        ai._predict = real
    assert len(periods) == good["replays"] and not any(periods.values())
    assert good["result"] == "better" and good["ai"] == 0 and good["ai_in"] == 1
    assert bad["result"] == "worse" and bad["ai_in"] == 0
    assert good["alarm"] == 0 and good["found"] == 1 and bad["alarm"] == 1 and "found" not in bad


# ---------- solar storms ----------

def test_storm_levels_are_saved_and_survive_bad_answers():
    with world({}) as (server, clock):
        assert storms.summary() is None and len(storms.seen()) == 244 * 8, "only the recorded mission is known"
        server.storms_at = [REAL_NOW - pd.Timedelta(days=20)]
        assert storms.refresh() == ""
        level, now = storms.seen(), REAL_NOW.tz_localize(None).floor("3h")
        assert level[now - pd.Timedelta(days=20)] == 5 and level.index[-1] == now - storms.SLOT and level.min() >= 0
        assert storms.ahead().index[0] == now
        for answer in (Reply(500), Reply(200, []), Reply(200, [{"time_tag": "x"}]), Reply(200, {"error": "x"}), Reply(200)):
            data.requests.get = lambda *args, **kwargs: answer
            note, _ = quiet(storms.refresh)
            assert "could not be updated" in note and storms.seen().equals(level), answer.body
        data.requests.get, server.now = server.get, server.now + pd.Timedelta(days=40)
        assert storms.summary() is None, "an old forecast must not be shown as today's level"
        storms.refresh()
        assert storms.seen()[now - pd.Timedelta(days=20)] == 5, "NOAA's list covers 30 days, so older ones must stay saved"


def test_detective_checks_for_a_storm():
    def finding(start, end, silent_since=None):
        case = ai.Case.__new__(ai.Case)
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        heard = pd.date_range(start - pd.Timedelta(days=60), end, freq="1h")
        case.start, case.end, case.df = start, end, pd.DataFrame({"x": 1.0}, index=heard if silent_since is None else heard[(heard < silent_since) | (heard >= start)])
        return case.storm()
    with world({}):
        assert finding("2020-10-25T12:00", "2020-10-26").startswith("No solar storm")
        text = finding("2020-09-28T06:00", "2020-09-28T18:00")
        assert text.startswith("There was a solar storm") and "highest level was 6 of 9, on 27 Sep 21:00" in text and "of all periods this long had a storm" in text, text
        assert finding("2020-09-30T12:00", "2020-09-30T18:00").startswith("No solar storm")
        assert finding("2020-10-01T12:00", "2020-10-01T18:00", "2020-09-26").startswith("There was"), "a storm during a long silence counts"
        assert "No storm levels" in finding("2023-01-05", "2023-01-06")


def test_storm_link_is_careful_with_small_numbers():
    storm = [d for d, v in storms.seen()["2020"].resample("1D").max().items() if v >= 5]
    calm = [d for d, v in storms.seen()["2020"].resample("1D").max().items() if v < 5]
    assert len(storm) >= 8, storm
    link = lambda events: score.storm_link({d: d in events for d in storm + calm}, 24)
    assert link(storm)["result"] == "more" and link(storm)["events"] == len(storm)
    assert link(storm[:1] + calm[:len(calm) // 8])["result"] == "same"
    assert link(calm[:50])["result"] == "same" and link([])["result"] == "few"
    assert score.storm_link({d: True for d in storm[:5] + calm}, 24)["result"] == "few"
    assert score.storm_link({pd.Timestamp("2023-01-01"): True}, 24)["calm_periods"] == 0


# ---------- the detective ----------

def test_numbers_the_checks_did_not_produce_are_caught():
    known = "Battery voltage was 3.77 V, 141 hours"
    assert ai.unsupported_numbers({"cause": "Drain to 3.77 V", "explanation": "After 141 hours", "next": "Look at CH1_current"}, known) == []
    assert ai.unsupported_numbers({"cause": "Drain", "next": "Check the 9.9 A fuse"}, known) == ["9.9"]


def test_checks_tell_filling_up_from_draining():
    event = {"start": pd.Timestamp("2020-06-07T12:00"), "end": pd.Timestamp("2020-06-08T00:00")}
    case = ai.Case("quetzal1", "battery_voltage", event, "3h")
    assert "in the last quarter 4.0" in case.compare("battery_voltage") and "first quarter of the event it was typically 3.8" in case.compare("battery_voltage"), case.compare("battery_voltage")
    assert "sent without an error" in case.bad_reading()


def test_silence_is_judged_by_the_satellites_own_habit():
    def finding(index):
        case = ai.Case.__new__(ai.Case)
        case.df, case.start, case.end = pd.DataFrame({"x": 1.0}, index=index), index[-1] - pd.Timedelta(hours=1), index[-1]
        return case.silence()
    end = pd.Timestamp("2026-01-01")
    every_two_days = pd.DatetimeIndex(sorted(t + pd.Timedelta(minutes=m) for t in pd.date_range(end=end, periods=30, freq="48h") for m in range(9)))
    steady = pd.date_range(end=end - pd.Timedelta(hours=60), periods=800, freq="1h").append(pd.date_range(end=end, periods=5, freq="1h"))
    assert "unusually long" not in finding(every_two_days)
    assert "unusually long" in finding(steady)
    assert "too little history" in finding(steady[-30:])


def test_rules_explain_the_june_2020_drop():
    build.CONFIG = {**build.CONFIG, "satellites": [{"id": "quetzal1", "name": "Q", "step": "3h", "moments": [{"at": "2020-06-08T12:00", "label": "June"}]}]}
    with world({}):
        quiet(build.main)
        case = page("quetzal1")["moments"][0]["forecasts"]["state_charge"]["case"]
        # A case solved with older rules is looked at again, and one with the current rules is not.
        saved = json.loads(build.CASES.read_text())
        for rules, cause in ((1, "charging back up"), (ai.RULES, "Old")):
            build.CASES.write_text(json.dumps({k: {**c, "rules": rules, "verdict": {**c["verdict"], "cause": "Old"}} for k, c in saved.items()}))
            quiet(build.main)
            assert cause in page("quetzal1")["moments"][0]["forecasts"]["state_charge"]["case"]["verdict"]["cause"]
    assert "charging back up" in case["verdict"]["cause"], case["verdict"]
    assert [s["finding"] for s in case["steps"] if s["title"] == "Was there a solar storm?"][0].startswith("No solar storm")


def detective(replies):
    """Runs the October 2020 case with these replies instead of a language model."""
    f = ai.forecast("quetzal1", "battery_voltage", "2020-10-27T12:00", "3h", 48, 0)
    series, first = data.table("quetzal1")["battery_voltage"].dropna(), f["check"].index[0]
    usual = ai.grid(series, "3h", first - pd.Timedelta(days=21), first).iloc[:-1]
    _, event = ai.surprises(ai.grid(series, "3h", first, "2020-10-27T12:00"), f["check"], usual, 2.5)
    sent, queue, keep = [], iter(replies), ai.requests.post
    def post(url, timeout, headers, json):
        sent.append(json)
        r = next(queue)
        return r if isinstance(r, Reply) else Reply(200, {"choices": [{"message": {"content": r}}], "usage": {"total_tokens": 100}})
    ai.LLM_KEY, ai.requests.post = "test", post
    try:
        return list(ai.investigate("quetzal1", "battery_voltage", event, "3h")), sent
    finally:
        ai.LLM_KEY, ai.requests.post = None, keep


CHECKS = ['{"why": "Voltage fell by 77.7 V", "check": "bad_reading"}', '<think>hm</think>{"why": "Was it heard?", "check": "silence"}', '{"check": "scan"}']
DONE = '{"cause": "Drain in silence", "explanation": "%s", "confidence": "high", "evidence": [2], "next": "Heater"}'


def test_detective_loop():
    steps, sent = detective(CHECKS + [DONE % "It fell by 55.5 V.", DONE % "Heard again after 141 hours."])
    assert steps[-1]["ai"] and "141" in steps[-1]["explanation"] and steps[-1]["tokens"] == 500
    assert steps[1]["why"] == "" and steps[2]["why"] == "Was it heard?"
    assert sent[0]["reasoning_effort"] == "low" and sent[0]["max_tokens"] >= 4000


def test_detective_works_with_a_model_that_has_no_effort_setting():
    steps, sent = detective([r for c in CHECKS + [DONE % "Heard again after 141 hours."] for r in (Reply(400), c)])
    assert steps[-1]["ai"] and "reasoning_effort" not in sent[-1]


def test_detective_waits_for_a_limit_per_minute_but_not_per_day():
    keep, ai.time = ai.time, Clock()
    try:
        busy = Reply(429, {}, {"Retry-After": "7.5"})
        steps, sent = detective([CHECKS[0], busy, CHECKS[1], busy, busy, CHECKS[2], DONE % "Heard again after 141 hours."])
        assert steps[-1]["ai"] and ai.time.t == 22.5
        steps, sent = detective([CHECKS[0], Reply(429, {}, {"Retry-After": "3600"})])
        assert not steps[-1]["ai"] and any("free limit" in s.get("text", "") for s in steps) and len(sent) == 2
    finally:
        ai.time = keep


def test_detective_gives_up_and_uses_the_rules():
    steps, sent = detective(["", "no json"] * 50)
    assert not steps[-1]["ai"] and len(sent) == ai.MAX_MISTAKES, "must not keep spending credit"
    steps, sent = detective([Reply(402)])
    assert not steps[-1]["ai"] and any("no credit" in s.get("text", "") for s in steps) and len(sent) == 1
    keep, ai.CASE_SECONDS = ai.CASE_SECONDS, -1
    try:
        steps, sent = detective(CHECKS)
    finally:
        ai.CASE_SECONDS = keep
    assert not steps[-1]["ai"] and any("too long" in s.get("text", "") for s in steps) and not sent


# ---------- phone messages ----------

def test_message_never_shows_the_token():
    TMP.mkdir(exist_ok=True)
    (TMP / "new.json").write_text(json.dumps([{"sat": "One", "signal": "Batt volt", "unit": "", "actual": 6.5, "expected": 8, "cause": "Drain", "confidence": "low"}]))
    def fail(request, timeout):
        assert "bot123:abc" in request.full_url and json.loads(request.data)["chat_id"] == "7"
        raise OSError(request.full_url)
    keep, notify.urllib.request.urlopen = notify.urllib.request.urlopen, fail
    os.environ.update(TELEGRAM_TOKEN="123:abc", TELEGRAM_CHAT="7")
    try:
        notify.main(TMP / "new.json")
        assert False, "should have stopped"
    except SystemExit as e:
        assert "123:abc" not in str(e) and "OSError" in str(e)
    finally:
        notify.urllib.request.urlopen = keep
        del os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT"]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok ", name[5:].replace("_", " "))
    shutil.rmtree(TMP, ignore_errors=True)
