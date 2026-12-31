# Plan

## The goal
Open a link on a phone, pick a satellite, and understand in a minute whether it is healthy and why something looks odd.

## Who does the work

| Job | Where it runs | Cost |
|---|---|---|
| Fetch packets, forecast, investigate, build the page | GitHub Actions, about every 3 hours | Free for public repositories |
| Serve the page | GitHub Pages | Free |
| Forecast model | Hugging Face model, downloaded and run inside GitHub Actions | Free |
| Detective's language model | Groq, free plan (or Hugging Face with bought credit) | Free for about 14 cases a day, then it falls back to fixed rules |
| Satellite packets | SatNOGS | Free account |
| Solar storm levels | NOAA | Free, no account |
| Laptop, Raspberry Pi | Nothing | |

## In the first version
- A watchlist of about 4 satellites: Quetzal-1 (recorded) and 3 live ones
- Choice of satellite, signal, time range and extra charts on the page
- A forecast with a likely range, and odd readings marked
- A detective case for each event, with its steps

## Not in the first version
- Any satellite on demand. Satellites are added in `watchlist.json`, and appear after a rebuild.
- An Investigate button. Cases are ready before the page opens, which is faster on a phone.
- Accounts or private pages. Anyone with the link can view it.

## What "live" means
Two delays add up: a volunteer station has to hear the satellite, then the next 3-hourly build has to run, and GitHub can start scheduled runs late. Expect hours, not seconds. The page always shows when the satellite was last heard and when the page was updated.

## Risks

| Risk | What we do |
|---|---|
| The live satellites we pick go silent | `scout.py` finds new ones, and the page keeps showing saved packets |
| The free AI credit runs out | One investigation per event, at most 3 per run, then fixed rules |
| The AI sounds sure but is wrong | Numbers are checked against the results, confidence is shown, and Milestone 4 measures accuracy |
| Raw signal names and units are confusing | Milestone 3 adds readable names in `profiles.json` |
| Too many false alarms | Several odd readings in a row are needed, and Milestone 4 tunes the limit |
| GitHub pauses the schedule after 60 days without activity | Re-enable it with one tap (see SETUP.md) |
