"""How good is the AI forecast? Replays past days and compares it with the simple average on the same days."""
import json

import numpy as np
import pandas as pd

import ai
import data

SCORES = data.CACHE / "scores.json"
REPLAYS = 60


def replays(series, step, n):
    """Pairs of (what was known, what then happened), spread evenly over the history and never overlapping."""
    full, out = ai.grid(series, step, series.index[0], series.index[-1]), []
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


def compare(pipe, series, step, n, sensitivity):
    """Average miss of both forecasts, whether the difference is bigger than chance, and how well events are noticed."""
    rows = []
    for past, actual in replays(series, step, n):
        real = actual.dropna()
        band = ai._predict(pipe, past, n, step)
        guess = {"ai": band.reindex(real.index), "simple": ai._baseline(past, n).reindex(real.index)}
        rows.append({k: float((g.mid - real).abs().mean()) for k, g in guess.items()}
                    | {k + "_in": float(((real >= g.low) & (real <= g.high)).mean()) for k, g in guess.items()} | alarms(past, actual, band, step, sensitivity))
    if len(rows) < 8:
        return None
    r = pd.DataFrame(rows)
    gain = r.simple - r.ai
    chance = 2 * gain.std() / len(r) ** .5
    result = "better" if gain.mean() > chance else "worse" if gain.mean() < -chance else "same"
    return {"replays": len(r), "result": result, **{k: float(f"{v:.4g}") for k, v in r.mean().items() if pd.notna(v)}}


def measure(page, horizon, sensitivity):
    """Scores for one satellite. Worked out again only when a day of new readings or another model arrives."""
    pipe, why = ai.forecaster()
    if pipe is None:
        return {"id": page["id"], "name": page["name"], "why": f"The AI forecast is not in use ({why}).", "signals": []}
    step = next(k for k, h in ai.HOURS.items() if h * 3600 == page["step"])
    key = f"{ai.FORECAST_MODEL}|{step}|{horizon}|{sensitivity}|{page['last'] // 86400}|{','.join(page['forecast'])}"
    saved = json.loads(SCORES.read_text()) if SCORES.exists() else {}
    if saved.get(page["id"], {}).get("key") != key:
        info, signals = {s["key"]: s for s in page["signals"]}, []
        for channel in page["forecast"]:
            series = data.table(page["id"])[channel].dropna()
            result = compare(pipe, series[pd.Timestamp(page["first"], unit="s"):], step, max(4, round(horizon / ai.HOURS[step])), sensitivity)
            signals.append({"label": info[channel]["label"], "unit": info[channel]["unit"], **(result or {"result": ""})})
        saved[page["id"]] = {"key": key, "by": ai.FORECAST_MODEL.split("/")[-1], "sensitivity": sensitivity, "hours": horizon, "signals": signals}
        SCORES.write_text(json.dumps(saved))
    return {"id": page["id"], "name": page["name"], "why": "", **{k: saved[page["id"]][k] for k in ("by", "sensitivity", "hours", "signals")}}
