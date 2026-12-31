# Architecture

```
SatNOGS packets ─┐
                 ├─► GitHub Actions, about every 3 hours: python build.py ─► site/ ─► GitHub Pages ─► phone
Quetzal-1 file ──┤        │                        │
NOAA storm levels ┘       │                        │
                          ▼                        ▼
             Hugging Face forecaster      Language model at Groq
             (runs inside the build)      (called over the internet)
```

The page is plain files. It never talks to SatNOGS, NOAA, Groq or Hugging Face, so no key can leak from it.

## Files

| File | Job |
|---|---|
| `watchlist.json` | **The settings.** Which satellites, how much history, how sensitive |
| `profiles.json` | Readable names, units and roles for signals. `scale` and `offset` turn coded values into real ones: value × scale + offset |
| `build.py` | Runs everything and writes `site/` |
| `data.py` | Downloads, stores and decodes packets |
| `ai.py` | Forecast, finding events, the detective's checks and loop |
| `storms.py` | Downloads and saves solar storm levels from NOAA |
| `scout.py` | Finds live satellites worth adding |
| `score.py` | Replays past days to see whether the AI forecast beats a simple average |
| `notify.py` | Sends a Telegram message about new live events, once its secrets exist |
| `tests.py` | Quick checks with stand-ins. No keys or downloads needed |
| `web/` | The page. Copied into `site/` as it is |
| `data/quetzal1.csv.gz` | Recorded Quetzal-1 mission |
| `data/kp2020.txt` | Solar storm levels during the Quetzal-1 mission |
| `data/cases.json` | Every past case. Written by the workflow, not by hand |
| `data/marks.json` | Your judgement of past cases. Edited by hand |
| `.github/workflows/update.yml` | The schedule. Three jobs: is an update due, build, publish. Only the last one can change the repository |
| `.github/workflows/check.yml` | Runs `tests.py` after every code change |
| `.github/workflows/scout.yml` | The "Find satellites to watch" button |

## One build, step by step
1. Bring back `cache/` from the last run: packets, forecast scores and the forecast model. Solved cases come from `data/cases.json`.
2. For each live satellite, download new packets, then older ones until 90 days are saved, and decode them with `satnogs-decoders`. See "Downloading from SatNOGS" below.
3. Forecast the last 2 days without showing them to the model, then compare with what happened.
4. Several readings in a row outside the likely range make an event.
5. For a new event, the detective loops: pick a check, read the result, pick the next. It stops when a cause fits, or after 7 checks. Solved events are reused.
6. Measure the forecast on past days. This is repeated only when a new day of readings arrives.
7. Write `site/data/index.json`, `score.json` and one file per satellite, then publish.
8. Commit new cases to `data/cases.json`, and send a phone message if a live satellite has a new event.

If a satellite fails, it is skipped and named in the satellite menu. If everything fails, the old site stays online.

## Downloading from SatNOGS
SatNOGS allows 6 packet requests a minute and sends 25 packets each time, newest first. So the code waits 10.5 seconds between requests, and takes at most one page from every 3 hours: enough for the charts, and gentle. Periods that did not fit in one run are remembered in `cache/frames.sqlite` and continued in the next. The first forecast needs about 5 to 8 days of readings, depending on how often a signal is received. In a simulation, a busy satellite has its 90 days after about 43 updates (11 days). A quiet one is complete in a day.

## Solar storms
NOAA's Kp index says every 3 hours how disturbed Earth's magnetic field is, from 0 to 9. A storm starts at 5. Every build gets NOAA's list of the last 30 days and its forecast for the next 3, both free and without a key. Older days stay in `cache/storms.json`. If NOAA does not answer, the saved levels are used and the page says so.

- **Page:** the level now and what NOAA expects, plus a small chart on the same time axis as the signals.
- **Detective:** the check "Was there a solar storm?" looks at the day before the event and the event itself, and at a long silence before it. When there was one, it also says how many periods of the same length had a storm, because by chance alone about a quarter of all 2-day periods do.
- **"How good is it?" page:** counts how often replayed periods raised an event, with and without a storm. It gives an answer only with at least 8 periods of each kind and 3 events, and says "more often" only when chance would do that less than 1 time in 20 (Fisher's exact test).

## Settings in `watchlist.json`

| Setting | Meaning |
|---|---|
| `id` | NORAD number, or `quetzal1` for the recording |
| `step` (optional) | `1h`, `3h`, `6h` or `1D`. Chosen from the data if left out |
| `forecast` (optional) | List of signal keys to forecast. The first is shown first |
| `sensitivity` | Higher means fewer alarms. Can also be set per satellite. The "How good is it?" page shows what the current value does. With the simple average, twice the value is used |
| `moments`, `open_at` | For recordings: the dates to replay, and the one to open on |
| `history_days` | Days shown for live satellites |
| `horizon_hours` | How far ahead to forecast |
| `forecast_signals` | How many signals to forecast when `forecast` is left out |
| `days_before_events` | Live satellites need this many days of history before odd readings count as an event. 30 if left out |
| `max_ai_cases_per_run` | Protects the free AI credit |

## Adding a check for the detective
In `ai.py`, add a method to `Case` that returns one or two sentences with the numbers already worked out, then one line in `CHECKS`.
