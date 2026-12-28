"""Quick checks with stand-ins for SatNOGS and the AI models, so no keys or downloads are needed: python tests.py"""
import json, os, tempfile
from pathlib import Path

os.environ.update(FORECAST_MODEL="none", HF_TOKEN="", LLM_KEY="", SATNOGS_TOKEN="test")

import numpy as np
import pandas as pd

import data
import ai
import build

TMP = Path(tempfile.mkdtemp())
data.CACHE = TMP
build.SITE, build.CASES = TMP / "site", TMP / "cases.json"
data.time.sleep = lambda s: None  # no pauses needed: nothing here talks to SatNOGS


def fake_satnogs(url, params=None, token=False):
    if "/satellites/" in url:
        sat = {"name": "Testsat", "norad_cat_id": 1, "status": "in orbit", "telemetries": [{"decoder": "test"}], "is_frequency_violator": False}
        return [sat, {**sat, "name": "Gone", "norad_cat_id": 2, "status": "re-entered"},
                {**sat, "name": "Violator", "norad_cat_id": 3, "is_frequency_violator": True}]
    if (params or {}).get("satellite") != "1":
        return {"results": [], "next": None}
    # 40 days of hourly packets. The battery drops for the last 12 hours.
    times = pd.date_range(end=pd.Timestamp.now("UTC").floor("h"), periods=960, freq="1h")
    return {"next": None, "results": [{"timestamp": t.isoformat(), "frame": f"{i:04x}"} for i, t in enumerate(times)]}


class FakeDecoder:
    @staticmethod
    def from_bytes(raw):
        return int.from_bytes(raw, "big")


def fake_fields(i):
    wave = np.sin(i / 24 * 2 * np.pi)
    return {"batt_volt": (6.5 if i >= 948 else 8) + .1 * wave + .001 * (i % 7), "panel_current": 100 + 50 * wave + i % 5,
            "batt_temp": 10 + 5 * wave + .1 * (i % 3), "callsign": 5}


def test_live_satellite_builds_and_broken_one_is_skipped():
    from satnogsdecoders import decoder
    data._get, data._decoder_class, decoder.get_fields = fake_satnogs, lambda name: FakeDecoder, fake_fields
    assert [s["id"] for s in data.satellites()[0]] == ["quetzal1", "1"]
    build.CONFIG = {**build.CONFIG, "satellites": [{"id": 1, "name": "Testsat"}, {"id": 99, "name": "Broken"}]}
    build.main()
    index = json.loads((build.SITE / "data" / "index.json").read_text())
    assert [s["id"] for s in index["satellites"]] == ["1"] and index["failed"][0]["name"] == "Broken"
    page = json.loads((build.SITE / "data" / "1.json").read_text())
    assert page["live"] and page["packets"] == 960 and "callsign" not in [s["key"] for s in page["signals"]]
    assert page["moments"][0]["forecasts"]["batt_volt"]["case"]["verdict"]["cause"]


def test_failed_forecast_uses_the_simple_average():
    class Broken:
        def predict_df(self, *args, **kwargs):
            raise ValueError("test")
    ai._pipe = Broken()
    ai.forecast.cache_clear()
    try:
        f = ai.forecast("quetzal1", "battery_voltage", "2020-09-10T12:00", "3h", 48, 0)
    finally:
        ai._pipe = None
        ai.forecast.cache_clear()
    assert f["by"] == "Simple average, not AI" and "ValueError" in f["why"] and len(f["ahead"]) == 16


def test_numbers_the_checks_did_not_produce_are_caught():
    known = "Battery voltage was 3.77 V, 141 hours"
    assert ai.unsupported_numbers({"cause": "Drain to 3.77 V", "explanation": "After 141 hours", "next": "Look at CH1_current"}, known) == []
    assert ai.unsupported_numbers({"cause": "Drain", "next": "Check the 9.9 A fuse"}, known) == ["9.9"]


def run_detective(replies):
    f = ai.forecast("quetzal1", "battery_voltage", "2020-10-27T12:00", "3h", 48, 0)
    series, first = data.table("quetzal1")["battery_voltage"].dropna(), f["check"].index[0]
    usual = ai.grid(series, "3h", first - pd.Timedelta(days=21), first).iloc[:-1]
    _, event = ai.surprises(ai.grid(series, "3h", first, "2020-10-27T12:00"), f["check"], usual, 2.5)
    queue, ai.LLM_KEY, real = iter(replies), "test", ai.ask
    ai.ask = lambda messages: next(queue)
    try:
        return list(ai.investigate("quetzal1", "battery_voltage", event, "3h"))
    finally:
        ai.LLM_KEY, ai.ask = None, real


def test_detective_loop():
    checks = ['{"why": "Voltage fell by 77.7 V", "check": "bad_reading"}', '<think>hm</think>{"why": "Was it heard?", "check": "silence"}', '{"check": "scan"}']
    done = '{"cause": "Drain in silence", "explanation": "%s", "confidence": "high", "evidence": [2], "next": "Heater"}'
    steps = run_detective(checks + [done % "It fell by 55.5 V.", done % "Heard again after 141 hours."])
    assert steps[-1]["ai"] and "141" in steps[-1]["explanation"]
    assert steps[1]["why"] == "" and steps[2]["why"] == "Was it heard?"


def test_detective_falls_back_to_rules():
    def no_credit():
        raise RuntimeError("the free credit has run out")
        yield
    steps = run_detective(no_credit())
    assert not steps[-1]["ai"] and any("free credit" in s.get("text", "") for s in steps)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok ", name)
