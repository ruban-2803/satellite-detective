"""How good is the AI forecast? Replays past days and compares it with the simple average on the same days."""
import json
import math

import numpy as np
import pandas as pd

import ai
import data
import storms

SCORES = data.CACHE / "scores.json"
REPLAYS = 60


def replays(series, step, n, last=None):
    """Pairs of (what was known, what then happened), spread evenly over the history and never overlapping.
    Signals with the same `last` replay the same days."""
    full, out = ai.grid(series, step, series.index[0], last or series.index[-1]), []
    for end in range(len(full), n, -n):
        past, actual = full.iloc[max(0, end - n - 1000):end - n], full.iloc[end - n:end]
        if past.notna().sum() >= 24 and actual.notna().sum() >= n / 2:
            out.append((past.loc[past.first_valid_index():], actual))
    return [out[i] for i in np.unique(np.linspace(0, len(out) - 1, REPLAYS).round().astype(int))] if out else []


def alarms(past, actual, band, step, sensitivity):
    """Did this period raise an event? And would it, if a fault had moved the last day by 3 times the usual spread, up or down?"""
    usual = past.iloc[-round(21 * 24 / ai.HOURS[step]):]
    spread, day = float(usual.quantile(.84) - usual.quantile(.16)) / 2, max(1, round(24 / ai.HOURS[step]))
    raised = ai.surprises(actual, band, usual, sensitivity)[1] is not None
    if raised or not spread or actual.iloc[-day:].notna().sum() < day / 2:
        return {"alarm": float(raised), "found": np.nan}
    found = []
    for move in (-3 * spread, 3 * spread):
        faulty = actual.copy()
        faulty.iloc[-day:] += move
        found.append(ai.surprises(faulty, band, usual, sensitivity)[1] is not None)
    return {"alarm": 0.0, "found": float(np.mean(found))}


def compare(pipe, series, step, n, sensitivity, last=None):
    """Average miss of both forecasts, whether the difference is bigger than chance, and how well events are noticed.
    Also which periods raised an event, by their start time."""
    rows, periods = [], {}
    for past, actual in replays(series, step, n, last):
        real = actual.dropna()
        band = ai._predict(pipe, past, n, step)
        guess = {"ai": band.reindex(real.index), "simple": ai._baseline(past, n).reindex(real.index)}
        rows.append({k: float((g.mid - real).abs().mean()) for k, g in guess.items()}
                    | {k + "_in": float(((real >= g.low) & (real <= g.high)).mean()) for k, g in guess.items()} | alarms(past, actual, band, step, sensitivity))
        periods[actual.index[0]] = bool(rows[-1]["alarm"])
    if len(rows) < 8:
        return None, periods
    r = pd.DataFrame(rows)
    gain = r.simple - r.ai
    chance = 2 * gain.std() / len(r) ** .5
    result = "better" if gain.mean() > chance else "worse" if gain.mean() < -chance else "same"
    return {"replays": len(r), "result": result, **{k: float(f"{v:.4g}") for k, v in r.mean().items() if pd.notna(v)}}, periods


def storm_link(periods, hours):
    """Do periods with a solar storm raise an event more often than periods without one?"""
    level, count = storms.seen(), {True: [0, 0], False: [0, 0]}  # with or without a storm: periods, and those with an event
    for start, event in periods.items():
        during = level[start:start + pd.Timedelta(hours=hours) - storms.SLOT]
        if len(during) >= hours / 3 * 0.9:
            stormy = bool(during.max() >= storms.STORM)
            count[stormy][0] += 1
            count[stormy][1] += event
    (n, k), (n_calm, k_calm) = count[True], count[False]
    out = {"periods": n, "events": k, "calm_periods": n_calm, "calm_events": k_calm, "result": "few"}
    if min(n, n_calm) >= 8 and k + k_calm >= 3:
        # Fisher's exact test: how often would chance alone put this many events, or more, in the stormy periods?
        chance = sum(math.comb(n, i) * math.comb(n_calm, k + k_calm - i) for i in range(k, min(n, k + k_calm) + 1)) / math.comb(n + n_calm, k + k_calm)
        out["result"] = "more" if chance < 0.05 else "same"
    return out


def measure(page, horizon, sensitivity):
    """Scores for one satellite. Worked out again only when a day of new readings or another model arrives."""
    pipe, why = ai.forecaster()
    if pipe is None:
        return {"id": page["id"], "name": page["name"], "why": f"The AI forecast is not in use ({why}).", "signals": []}
    step = next(k for k, h in ai.HOURS.items() if h * 3600 == page["step"])
    key = f"2|{ai.FORECAST_MODEL}|{step}|{horizon}|{sensitivity}|{page['last'] // 86400}|{[s for s in page['signals'] if s['key'] in page['forecast']]}"
    saved = json.loads(SCORES.read_text()) if SCORES.exists() else {}
    if saved.get(page["id"], {}).get("key") != key:
        info, signals, events = {s["key"]: s for s in page["signals"]}, [], {}
        first, last = pd.Timestamp(page["first"], unit="s"), pd.Timestamp(page["last"], unit="s")
        for channel in page["forecast"]:
            series = data.table(page["id"])[channel].dropna()
            result, periods = compare(pipe, series[first:], step, max(4, round(horizon / ai.HOURS[step])), sensitivity, last)
            for start, event in periods.items():  # one answer per period: did any signal raise an event?
                events[start] = events.get(start, False) or event
            signals.append({"label": info[channel]["label"], "unit": info[channel]["unit"], **(result or {"result": ""})})
        saved[page["id"]] = {"key": key, "by": ai.FORECAST_MODEL.split("/")[-1], "sensitivity": sensitivity, "hours": horizon, "signals": signals, "storms": storm_link(events, horizon)}
        SCORES.write_text(json.dumps(saved))
    return {"id": page["id"], "name": page["name"], "why": "", **{k: saved[page["id"]][k] for k in ("by", "sensitivity", "hours", "signals", "storms")}}
