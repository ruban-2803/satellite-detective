"""Builds the whole website into site/. GitHub runs this on a schedule: python build.py"""
import json, os, shutil, sys

import pandas as pd

import data  # first: it reads .env when there is one
import ai

ROOT, SITE = data.ROOT, data.ROOT / "site"
CASES = data.CACHE / "cases.json"
CONFIG = json.loads((ROOT / "watchlist.json").read_text())


def clean(values):
    return [None if pd.isna(v) else float(f"{v:.5g}") for v in values]


def pick_forecast_signals(entry, signals):
    if entry.get("forecast"):
        return [k for k in entry["forecast"] if any(s["key"] == k for s in signals)]
    useful = [s["key"] for s in signals if s["changes"] and s["role"] not in ("reset", "sensor_error")]
    return useful[:CONFIG["forecast_signals"]]


def solve(sat, channel, event, step, saved, budget):
    """Run the detective once per event. Later runs reuse the saved case, so AI credit is not spent twice."""
    key, near = f"{sat}|{channel}|{event['start'].isoformat()}", pd.Timedelta(hours=CONFIG["horizon_hours"])
    # As time moves on, the same event can seem to start a little later. Treat that as the same case.
    for k in saved:
        if k.startswith(f"{sat}|{channel}|") and abs(pd.Timestamp(k.split("|")[2]) - event["start"]) <= near:
            key = k
    old = saved.get(key)
    want_ai = bool(ai.LLM_KEY) and budget["left"] > 0
    if old and (old["ai"] or not want_ai):
        return old
    if want_ai:
        budget["left"] -= 1
    key_backup, ai.LLM_KEY = ai.LLM_KEY, ai.LLM_KEY if want_ai else None
    try:
        steps = list(ai.investigate(sat, channel, event, step))
    finally:
        ai.LLM_KEY = key_backup
    start, verdict = steps[0], next(s for s in steps if s["type"] == "verdict")
    saved[key] = {"ai": verdict["ai"], "by": start["by"] if verdict["ai"] else "Fixed rules, not AI", "verdict": verdict,
                  "steps": [s for s in steps if s["type"] == "step"], "note": next((s["text"] for s in steps if s["type"] == "note"), "")}
    return saved[key]


def build_satellite(entry, saved, budget):
    sat, live, note = entry["id"], entry["id"] != data.RECORDED, ""
    if live:
        try:
            print(f"  {data.refresh(sat)} new packets")
        except data.DataError as e:
            note = str(e)  # carry on with what is already saved
            print("  " + note)
    df, signals = data.table(sat), data.signals(sat)
    if live:
        df = df[df.index[-1] - pd.Timedelta(days=CONFIG["history_days"]):]
    wanted = pick_forecast_signals(entry, signals)
    if not wanted:
        raise data.DataError("None of this satellite's signals change, so there is nothing to show.")
    # Recorded data shows every known signal; live satellites can have hundreds, so keep the most useful.
    signals = [s for s in signals if s["key"] in wanted] + [s for s in signals if s["key"] not in wanted and (s["changes"] or not live)][:24]
    step = entry.get("step") or ai.pick_step(df[wanted[0]].dropna(), df.index[-1])
    hours, horizon, sens = ai.HOURS[step], CONFIG["horizon_hours"], entry.get("sensitivity", CONFIG["sensitivity"])
    ahead = max(4, round(horizon / hours))
    grid = pd.date_range(df.index[0].floor(step), df.index[-1].floor(step) + ahead * pd.Timedelta(hours=hours), freq=step)
    index = {t: i for i, t in enumerate(grid)}

    moments = []
    for m in entry.get("moments") or [{"at": df.index[-1].isoformat(), "label": "Latest"}]:
        asof, forecasts = pd.Timestamp(m["at"]), {}
        for channel in wanted:
            series = data.table(sat)[channel].dropna()
            when = min(asof, series.index[-1])
            try:
                f = ai.forecast(sat, channel, when.isoformat(), step, horizon, len(series))
            except data.DataError as e:
                forecasts[channel] = {"problem": str(e)}
                continue
            first = f["check"].index[0]
            actual = ai.grid(series, step, first, when)
            usual = ai.grid(series, step, first - pd.Timedelta(days=21), first).iloc[:-1]
            odd, event = ai.surprises(actual, f["check"], usual if usual.notna().sum() > 5 else series, sens)
            band = pd.concat([f["check"], f["ahead"]])
            band = band[band.index.isin(index)]
            forecasts[channel] = {
                "from": index[band.index[0]], "now": index[when.floor(step)],
                "low": clean(band.low), "mid": clean(band.mid), "high": clean(band.high),
                "odd": [index[t] for t in odd if t in index],
                "event": event and {"start": index[event["start"]], "end": index[event["end"]], "actual": event["actual"], "expected": event["expected"]},
                "case": solve(sat, channel, event, step, saved, budget) if event else None,
                "by": f["by"], "why": f["why"],
            }
        moments.append({"at": int(asof.timestamp()), "label": m["label"], "forecasts": forecasts})

    opened = [i for i, m in enumerate(entry.get("moments") or []) if m["at"] == entry.get("open_at")]
    daily = df.index.to_series().resample("1D").count()
    return {
        "id": sat, "name": entry["name"], "live": live, "note": note, "packets": len(df),
        "first": int(df.index[0].timestamp()), "last": int(df.index[-1].timestamp()),
        "step": hours * 3600, "start": int(grid[0].timestamp()), "count": len(grid),
        "first_day": int(daily.index[0].timestamp()), "daily": [int(v) for v in daily],
        "heard": [int(v > 0) for v in df.index.to_series().resample(step).count().reindex(grid, fill_value=0)],
        "signals": [{k: s[k] for k in ("key", "label", "unit")} for s in signals], "forecast": wanted,
        "values": {s["key"]: clean(ai.grid(df[s["key"]].dropna(), step, grid[0], grid[-1])) for s in signals if df[s["key"]].notna().any()},
        "moments": moments, "open": opened[0] if opened else len(moments) - 1,
    }


def main():
    out = SITE.with_name("site.new")  # swap in at the end, so a crash never leaves half a site
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "web", out)
    (out / "data").mkdir()
    saved = json.loads(CASES.read_text()) if CASES.exists() else {}
    budget, listed, failed = {"left": CONFIG["max_ai_cases_per_run"]}, [], []
    for entry in CONFIG["satellites"]:
        entry["id"] = str(entry["id"])
        print(entry["name"])
        try:
            result = build_satellite(entry, saved, budget)
        except data.DataError as e:
            print(f"  skipped: {e}")
            failed.append({"name": entry["name"], "why": str(e)})
            continue
        except Exception as e:  # one broken satellite must not take the site down
            print(f"  skipped: {type(e).__name__}: {e}")
            failed.append({"name": entry["name"], "why": f"Something went wrong ({type(e).__name__})."})
            continue
        (out / "data" / f"{entry['id']}.json").write_text(json.dumps(result, separators=(",", ":")))
        listed.append({"id": entry["id"], "name": entry["name"], "live": result["live"]})
        for m in result["moments"]:
            cases = [f"{c}: {f['case']['verdict']['cause']}" for c, f in m["forecasts"].items() if f.get("case")]
            print(f"  {m['label']}: {'; '.join(cases) or 'nothing odd'}")
    if not listed:
        sys.exit("No satellite could be built, so the old site stays online.")
    (out / "data" / "index.json").write_text(json.dumps({"built": int(pd.Timestamp.now("UTC").timestamp()), "satellites": listed, "failed": failed}))
    CASES.write_text(json.dumps(saved))
    shutil.rmtree(SITE, ignore_errors=True)
    out.rename(SITE)
    print(f"Done: {len(listed)} satellite(s) in site/")


if __name__ == "__main__":
    main()
