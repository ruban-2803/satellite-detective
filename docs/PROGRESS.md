# Progress

**Now:** Milestone 1 is online at https://ruban-2803.github.io/satellite-detective/. Left to see: the link on a real phone, and the first scheduled run.

**Waiting for Ruban:** the `HF_TOKEN` secret (Milestone 2), the `SATNOGS_TOKEN` secret and a choice of 3 satellites (Milestone 3), marks for past cases (Milestone 4), and the two Telegram secrets (Milestone 5, optional).

## Tested on the real link
- The GitHub build and publishing, with the real Chronos-3 model: all 24 Quetzal-1 forecasts came from it
- It finds the October 2020 event: 141 hours of silence, then battery at 3.77 V where 4.24 V was expected
- The AI forecast raises 2 events on Quetzal-1. The simple average raised 6
- On its last day heard (21 November 2020), none of the 6 forecast signals looked odd, so there was no warning of the final loss
- AI forecast against the simple average, 60 replays of 2 days per signal: better for 5 of 6 signals, too close to call for battery charge
- The AI's likely range is a little too wide: 85% to 92% of readings fall inside, and the aim is 80%
- Past cases are committed to `data/cases.json` by the workflow

## Tested with stand-ins only (`python tests.py`)
- A live satellite from download to page, a broken satellite, reused cases, a failing forecast, the detective's loop and its fallback to fixed rules
- Both pages at 390 px, light and dark, in a browser on a computer
- One real packet, the example in the SatNOGS API description, decodes

## Not tested yet
- Downloading packets from SatNOGS with a real key
- The real language model
- Sending a real Telegram message
- A scheduled run, and a real phone

## Log
| Date | What changed |
|---|---|
| 28 Dec 2026 | First version, made for the laptop |
| 28 Dec 2026 | Changed to a site that GitHub builds and hosts. Project files written |
| 28 Dec 2026 | Added the workflows missing from the first upload and turned on Pages. The link is online |
| 28 Dec 2026 | Fixed: SatNOGS calls active satellites "in orbit" now, so no live satellite was found. It finds 83 with the fix |
| 28 Dec 2026 | Fixed: a failing AI forecast lost the whole satellite. It uses the simple average now, and the page says so |
| 28 Dec 2026 | The number check also covers the detective's reasons and its "look at next" advice |
| 28 Dec 2026 | Added the "How good is it?" page, past cases, marks by hand, phone messages (off until the secrets exist) and `tests.py` |
