"""Builds the whole website into site/. GitHub runs this on a schedule: python build.py"""
import json, os, shutil, sys, time

import pandas as pd

import data  # first: it reads .env when there is one
import ai
import score
import storms

ROOT, SITE = data.ROOT, data.ROOT / "site"
KEPT = ROOT / "data" / "cases.json"  # past cases, committed by the GitHub workflow
CASES = KEPT if os.getenv("GITHUB_ACTIONS") else data.CACHE / "cases.json"  # a build on a computer leaves the kept ones alone
NEW = data.CACHE / "new_cases.json"  # read by notify.py
MARKED = ROOT / "data" / "marks.json"
MARKS = ("right", "wrong", "unclear", "false alarm")
CONFIG = {"history_days": 90, "horizon_hours": 48, "sensitivity": 1.5, "forecast_signals": 6, "max_ai_cases_per_run": 3, "days_before_events": 30} | data.read_json("watchlist.json")
SATNOGS_PAGES, SATNOGS_MINUTES = 80, 16  # the most to ask from SatNOGS in one run, shared by all live satellites


def watched():
    """The satellites to build, and the entries that cannot be used, with the reason. The list is edited by hand."""
    good, bad = [], []
    for i, e in enumerate(CONFIG.get("satellites") or [], 1):
        e = dict(e) if isinstance(e, dict) else {}
        e["id"] = str(e.get("id", "")).strip()
        e["name"] = str(e.get("name") or e["id"] or f"Entry {i}")
        if e["id"] != data.RECORDED and not e["id"].isdigit():
            why = f"The id must be the NORAD number, not \"{e['id']}\"."
        elif e["id"] in [g["id"] for g in good]:
            why = "It is in the list twice."
        elif e.get("step") not in (None, *ai.HOURS):
            why = f"The step must be one of {', '.join(ai.HOURS)}."
        else:
            good.append(e)
            continue
        bad.append({"name": e["name"], "why": why})
        print(f"::warning file=watchlist.json::{e['name']} was left out. {why}")
    return good, bad


def clean(values):
    return [None if pd.isna(v) else float(f"{v:.5g}") for v in values]


def pick_forecast_signals(entry, signals):
    if entry.get("forecast"):
        return [k for k in entry["forecast"] if any(s["key"] == k for s in signals)]
    useful = [s for s in signals if s["changes"] and not s["counter"] and s["role"] not in ("reset", "sensor_error")]
    if entry["id"] not in data.PROFILES:  # nobody chose an order: take one of each kind first, so six solar cells do not fill the list
        seen = {}
        turn = {s["key"]: seen.update({s["role"]: seen.get(s["role"], 0) + 1}) or seen[s["role"]] for s in useful}
        useful.sort(key=lambda s: (not s["role"], turn[s["key"]]))
    return [s["key"] for s in useful[:CONFIG["forecast_signals"]]]


def solve(sat, channel, event, step, saved, budget):
    """Run the detective once per event. Later runs reuse the saved case, so AI credit is not spent twice."""
    key, near = f"{sat}|{channel}|{event['start'].isoformat()}", pd.Timedelta(hours=CONFIG["horizon_hours"])
    # As time moves on, the same event can seem to start a little later. Treat that as the same case.
    for k in saved:
        if k.startswith(f"{sat}|{channel}|") and abs(pd.Timestamp(k.split("|")[2]) - event["start"]) <= near:
            key = k
    old = saved.get(key)
    want_ai = bool(ai.LLM_KEY) and budget["left"] > 0
    # Look again when the checks have improved since, but never replace an AI verdict by fixed rules only because the AI is not available now.
    if old and (old["ai"] and not want_ai or old.get("rules") == ai.RULES and (old["ai"] or not want_ai)):
        return old
    if want_ai:
        budget["left"] -= 1
    key_backup, ai.LLM_KEY = ai.LLM_KEY, ai.LLM_KEY if want_ai else None
    try:
        steps = list(ai.investigate(sat, channel, event, step))
    finally:
        ai.LLM_KEY = key_backup
    start, verdict = steps[0], next(s for s in steps if s["type"] == "verdict")
    if want_ai:
        print(f"  {channel}: the detective used {verdict['tokens']} tokens")
        if any(w in s["text"] for s in steps if s["type"] == "note" for w in ("no credit", "key was refused", "free limit")):
            budget["left"] = 0  # the next case would fail the same way
    saved[key] = {"ai": verdict["ai"], "rules": ai.RULES, "by": start["by"] if verdict["ai"] else "Fixed rules, not AI", "verdict": verdict,
                  "steps": [s for s in steps if s["type"] == "step"], "note": next((s["text"] for s in steps if s["type"] == "note"), ""),
                  "actual": float(f"{event['actual']:.4g}"), "expected": float(f"{event['expected']:.4g}")}
    return saved[key]


def read_marks():
    """Marks a person gave, and what is wrong with the file, if anything. It is edited by hand, so a typo must not stop the build."""
    if not MARKED.exists():
        return {}, ""
    try:
        marks = {k: str(v).strip().lower() for k, v in json.loads(MARKED.read_text()).items()}
    except (OSError, ValueError, AttributeError):
        return {}, "data/marks.json could not be read, so no marks are shown. Check its commas and quotes."
    bad = [k for k, v in marks.items() if v not in MARKS]
    return marks, f"Not understood in data/marks.json: {', '.join(bad)}. Use {', '.join(MARKS)}." if bad else ""


def past_cases(saved, names, marks):
    """Cases ready for the page, newest first."""
    out = []
    for key, c in saved.items():
        sat, channel, start = key.split("|")
        name = f"{sat}/{channel}/{start[:10]}"
        p = data.PROFILES.get(sat, {}).get("signals", {}).get(channel, {})
        out.append({"id": name, "sat": names.get(sat, sat), "signal": p.get("label", channel.replace("_", " ").strip().capitalize()), "unit": p.get("unit", ""),
                    "start": int(pd.Timestamp(start).timestamp()), "actual": c["actual"], "expected": c["expected"], "cause": c["verdict"]["cause"],
                    "confidence": c["verdict"]["confidence"], "ai": c["ai"], "mark": marks.get(name, "") if marks.get(name) in MARKS else ""})
    return sorted(out, key=lambda c: -c["start"])


def build_satellite(entry, saved, budget, pages):
    sat, live, note = entry["id"], entry["id"] != data.RECORDED, ""
    if live:
        try:
            print(f"  {data.refresh(sat, CONFIG['history_days'], pages)} new packets")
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
    # A short history misses what is normal, such as equipment that is only switched on every few weeks.
    days = (df.index[-1] - df.index[0]).days
    young = live and days < CONFIG["days_before_events"]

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
            odd, event = ai.surprises(actual, f["check"], usual if usual.notna().sum() > 5 else series, sens * (1 if f["by"] != ai.SIMPLE else ai.SIMPLE_FACTOR))
            event = None if young else event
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

    level, measured = storms.on_grid(step, grid), storms.seen()
    opened = [i for i, m in enumerate(entry.get("moments") or []) if m["at"] == entry.get("open_at")]
    daily = df.index.to_series().resample("1D").count()
    return {
        "id": sat, "name": entry["name"], "live": live, "note": note, "young": {"days": days, "need": CONFIG["days_before_events"]} if young else None, "packets": len(df),
        "first": int(df.index[0].timestamp()), "last": int(df.index[-1].timestamp()),
        "step": hours * 3600, "start": int(grid[0].timestamp()), "count": len(grid),
        "first_day": int(daily.index[0].timestamp()), "daily": [int(v) for v in daily],
        "heard": [int(v > 0) for v in df.index.to_series().resample(step).count().reindex(grid, fill_value=0)],
        "signals": [{k: s[k] for k in ("key", "label", "unit")} for s in signals], "forecast": wanted,
        "values": {s["key"]: clean(ai.grid(df[s["key"]].dropna(), step, grid[0], grid[-1])) for s in signals if df[s["key"]].notna().any()},
        "storm": clean(level), "storm_ahead": int((grid + pd.Timedelta(hours=hours) <= measured.index[-1] + storms.SLOT).sum()),  # from here on it is NOAA's forecast
        "moments": moments, "open": opened[0] if opened else len(moments) - 1,
    }


def main():
    out = SITE.with_name("site.new")  # swap in at the end, so a crash never leaves half a site
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(ROOT / "web", out)
    (out / "data").mkdir()
    saved = next((json.loads(p.read_text()) for p in (CASES, KEPT) if p.exists()), {})
    known, scores = set(saved), []
    entries, failed = watched()
    storm_note = storms.refresh()
    budget, listed = {"left": CONFIG["max_ai_cases_per_run"]}, []
    data.stop_at = time.monotonic() + SATNOGS_MINUTES * 60
    pages = max(3, min(data.MAX_PAGES, SATNOGS_PAGES // max(1, sum(e["id"] != data.RECORDED for e in entries))))
    for entry in entries:
        print(entry["name"])
        try:
            result = build_satellite(entry, saved, budget, pages)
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
        try:
            scores.append(score.measure(result, CONFIG["horizon_hours"], entry.get("sensitivity", CONFIG["sensitivity"])))
        except Exception as e:  # the score is an extra, the site matters more
            print(f"  not scored: {type(e).__name__}: {e}")
    if not listed:
        sys.exit("No satellite could be built, so the old site stays online.")
    (out / "data" / "index.json").write_text(json.dumps({"built": int(pd.Timestamp.now("UTC").timestamp()), "satellites": listed, "failed": failed, "storm": storms.summary(), "storm_note": storm_note}))
    names, (marks, problem) = {s["id"]: s["name"] for s in listed}, read_marks()
    (out / "data" / "score.json").write_text(json.dumps({"forecast": scores, "cases": past_cases(saved, names, marks), "problem": problem}))
    CASES.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    live = {s["id"] for s in listed if s["live"]}
    NEW.write_text(json.dumps(past_cases({k: c for k, c in saved.items() if k not in known and k.split("|")[0] in live}, names, marks)))
    shutil.rmtree(SITE, ignore_errors=True)
    out.rename(SITE)
    print(f"Done: {len(listed)} satellite(s) in site/")


if __name__ == "__main__":
    main()
