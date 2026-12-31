# Decisions

| Date | Decision | Why |
|---|---|---|
| 28 Dec 2026 | Topic: a detective for satellite telemetry | Chosen over a customer-message assistant and a model-testing agent |
| 28 Dec 2026 | A web link only. Nothing on the laptop or Pi | It must work from a phone at any time |
| 28 Dec 2026 | GitHub Actions builds, GitHub Pages serves | Free for public repositories, one place for everything, and the page never sleeps |
| 28 Dec 2026 | Not Hugging Face Spaces for the main site | Since mid-2026, users report that free accounts cannot host ordinary Gradio or Docker apps there. The free GPU option allows only Gradio, 5 GPU minutes a day |
| 28 Dec 2026 | Results are prepared in advance | Fast on a phone, and no keys in the page. The cost is waiting up to a few hours |
| 28 Dec 2026 | Forecaster: `amazon/chronos-3-mini` | Its makers aim it at computers without a graphics card, which is what GitHub gives us |
| 28 Dec 2026 | Detective: `deepseek-ai/DeepSeek-V4.1-Flash:cheapest` | The example model in Hugging Face's own guide. Can be swapped with `LLM_MODEL` |
| 28 Dec 2026 | Code does the maths, AI picks checks | Stops made-up numbers |
| 28 Dec 2026 | A recorded mission is always on the page | A known failure to test against, and something to show when live satellites are quiet |
| 28 Dec 2026 | Keep `amazon/chronos-3-mini` | On Quetzal-1 it beat the simple average for 5 of 6 signals, and the sixth was too close to call |
| 28 Dec 2026 | Past cases live in `data/cases.json`, committed by the workflow | They survive when GitHub clears its cache. The cost: the workflow can write to the repository, and a local copy needs `git pull` |
| 28 Dec 2026 | Marks are typed into `data/marks.json` | Can be edited on GitHub from a phone, without a login or a server for the page |
| 31 Dec 2026 | At most one page of packets from every 3 hours, 10.5 seconds apart | SatNOGS allows 6 requests a minute. Reading every packet of a busy satellite would never catch up |
| 31 Dec 2026 | `sensitivity` 1.5 instead of 2.5 | Measured on all of Quetzal-1 with the AI forecast: it notices 80% of added faults (3 times the usual spread, one day long) instead of 51%, and raises events for about 11 separate incidents in 207 days |
| 31 Dec 2026 | The simple average needs twice the surprise | At the same sensitivity it raises 4 to 6 times as many events |
| 31 Dec 2026 | The language model thinks at `low` effort | Its default is `high`, which could use up the reply limit and the free credit. Change it with `LLM_EFFORT` |
| 31 Dec 2026 | Ask GitHub for a run every hour, and stop early if the page is less than about 3 hours old | GitHub started only 8 of about 23 scheduled runs in 3 days |
| 31 Dec 2026 | The build job cannot write to the repository. A separate job publishes | The build runs downloaded libraries, so it should not be able to change anything |
| 31 Dec 2026 | Detective: `openai/gpt-oss-120b` on Groq's free plan | Hugging Face gives free accounts no credit for language models any more, and GitHub Models closed in July 2026. Hugging Face still works when only `HF_TOKEN` is set and the account has credit |
| 31 Dec 2026 | Live satellites: SNUGLITE, UWE-4 and GRBBeta | Their packets could be decoded in a test with real ones, and they showed useful signals |
| 31 Dec 2026 | UWE-4's battery current keeps the role `battery_flow`, and its label says "+ draining" | When it is positive, the charge goes down in the next readings. On Quetzal-1 plus means charging |
| 31 Dec 2026 | Quetzal-1 is last in `watchlist.json` | The AI solves at most 3 cases per update, in the order of the list. New live events go before cases from 2020 |
| 31 Dec 2026 | No events for a live satellite before it has 30 days of history | GRBBeta switches equipment on for days at a time. With 12 days of history that raised a false alarm |
| 31 Dec 2026 | Solar storms instead of weather on Earth | We looked at the packet formats of 13 live satellites and found no weather sensors. Storm levels are free, and storms can disturb satellites |
| 31 Dec 2026 | Storms are an addition. The forecast of the readings stays | The detective finds odd readings by comparing them with that forecast |
| 31 Dec 2026 | A storm is never named as the cause by the fixed rules | Storms are common: about a quarter of all 2-day periods have one. The same timing can easily be chance |

## Still open
- Whether odd readings come more often during solar storms. Quetzal-1 cannot tell: only 5 of its 99 two-day periods had a storm
- Whether the AI forecast also beats a simple average on the live satellites (Milestone 4)
