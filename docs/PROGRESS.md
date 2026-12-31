# Progress

**Now:** Milestone 1 is online at https://ruban-2803.github.io/satellite-detective/. Left to see: the link on a real phone.

**Waiting for Ruban:** marks for past cases (Milestone 4), and the two Telegram secrets (Milestone 5, optional).

## Tested on the real link
- The GitHub build and publishing, with the real Chronos-3 model: all 24 Quetzal-1 forecasts came from it
- It finds the October 2020 event: 141 hours of silence, then battery at 3.77 V where 4.24 V was expected
- On its last day heard (21 November 2020), none of the 6 forecast signals looked odd, so there was no warning of the final loss
- AI forecast against the simple average, 60 replays of 2 days per signal: better for 5 of 6 signals, too close to call for battery charge
- The AI's likely range is a little too wide: 85% to 92% of readings fall inside, and the aim is 80%
- Past cases are committed to `data/cases.json` by the workflow
- Scheduled runs work, but GitHub started only 8 of about 23 in the first 3 days

## Measured on the whole Quetzal-1 mission, with the real model
- 570 periods of 2 days. At sensitivity 1.5 the detector raises events for about 11 separate incidents in 207 days, and notices 80% of added faults (3 times the usual spread, one day long). At the old 2.5 it noticed 51%
- It found two battery drops nobody had pointed out: 7 June (charge 1%) and 25 June 2020 (charge 2%)

## Live satellites on the real link
- SNUGLITE, UWE-4 and GRBBeta downloaded with the real key in 12.5 minutes, together with the build. UWE-4 got AI forecasts for all 6 signals at once. The other two had about 4 days of packets and need more
- Units and conversions come from the SatNOGS decoders and dashboards. GRBBeta sends coded values: battery volts times 2048, and temperatures in kelvin times 128. The conversion of its solar inputs is our own: volts times amps then matches the reported power
- The first live events, on GRBBeta, were a false alarm. On 30 December its battery drain rose from about 85 to 500 mA. With 12 days of history that looked odd. With 21 days it was normal: the same power outputs were on from 10 to 18 December. Events now need 30 days of history
- First verdicts of the real language model (`gpt-oss-120b`, about 4,000 to 8,700 tokens a case): it called the June 2020 battery drop a sensor error, with high confidence. That is wrong. The voltage rose from 3.86 to 4.23 V within a day, and the charging current followed the solar current. With clearer checks, 2 of its 3 verdicts on that drop say it was real, and 1 still blames the sensor. The three signals of one incident are investigated separately, so their verdicts can disagree
- Solar storm level, forecast and chart, in a browser at 390 px, light and dark
- Not done yet: comparing single values with dashboard.satnogs.org

## Tested with real packets of live satellites, on a computer
- 6 to 10 days of packets from SatNOGS Network for GRBBeta, UWE-4, SNUGLITE and CUBEBEL-2, with the real decoder. UWE-4 and SNUGLITE got Chronos-3 forecasts for all 6 signals and no events. The other two need more history

## Solar storms, tested with real NOAA levels
- On Quetzal-1, 5 of 99 two-day periods had a storm. 1 of those 5 raised an event, and 10 of the 94 others did. Too few to tell
- No storm during the October 2020 battery case: the highest level around it was 4
- In the last year, 26% of all 2-day periods had a storm, so the detective always says how common one is

## Tested with stand-ins only (`python tests.py`)
- Downloading from a stand-in with the real SatNOGS limits (25 packets a page, 6 requests a minute): 90 days without holes, also after an interruption
- A live satellite from download to page, broken and mistyped entries, reused cases, a failing forecast, the detective's loop and its fallback to fixed rules
- Every satellite, moment and signal in a real browser at 390 px, light and dark, with touch
- One real packet, the example in the SatNOGS API description, decodes

## Not tested yet
- Sending a real Telegram message
- A real phone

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
| 31 Dec 2026 | Fixed: SatNOGS allows 6 requests a minute, and the code asked 40. Live satellites and `scout.py` would have been cut off almost at once. Older history is now filled in too |
| 31 Dec 2026 | Fixed: the language model could use up its reply limit by thinking, and a slow one could block the website. Token use per case is printed in the build log |
| 31 Dec 2026 | Fixed: any silence over 24 hours counted as unusual, also for satellites that are only heard every other day |
| 31 Dec 2026 | A mistake in `watchlist.json` is explained, and one bad entry no longer stops the others |
| 31 Dec 2026 | Detector tuned with measurements, and its numbers are shown on the "How good is it?" page |
| 31 Dec 2026 | The workflow tries every hour, saves packets even when a build fails, and only its last job can change the repository. Tests run after every code change |
| 31 Dec 2026 | Page: bigger touch targets, readable large numbers, and odd signals can be tapped |
| 31 Dec 2026 | First run of `scout.py` with a real key stopped at a satellite whose packets could not be decoded. Fixed, with a test |
| 31 Dec 2026 | The Hugging Face token works, but the account has no credit. Added Groq, which has a free plan |
| 31 Dec 2026 | Real packets showed that "payload" was read as "load", and that solar cells crowded out other signals. Both fixed |
| 31 Dec 2026 | `scout.py` ran with a real key: 83 satellites tried in 65 minutes, 25 in the table |
| 31 Dec 2026 | Added SNUGLITE, UWE-4 and GRBBeta to the watchlist |
| 31 Dec 2026 | Added solar storms: the level now and NOAA's forecast, a chart, a new check for the detective, and a count of events with and without a storm |
| 31 Dec 2026 | Readable names, units and conversions for the three live satellites |
| 31 Dec 2026 | Fixed: an update that waited in the queue did not see the cases saved in the meantime, solved them again and overwrote them |
| 31 Dec 2026 | Fixed: live satellites with little history raised events for normal behaviour |
