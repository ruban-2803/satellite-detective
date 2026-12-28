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

## Still open
- Which 3 live satellites (Milestone 3)
- Whether the AI forecast also beats a simple average on the live satellites (Milestone 4)
