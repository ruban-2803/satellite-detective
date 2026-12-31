# Satellite Detective: working rules

Goal: one web link that works on a phone. Nothing runs on a laptop or a Raspberry Pi. GitHub Actions builds a static site every 3 hours and GitHub Pages serves it.

Read `docs/MILESTONES.md` and `docs/PROGRESS.md` first. Work on the first unfinished milestone unless told otherwise.

## Commands
- Build without AI, no keys needed: `FORECAST_MODEL=none python build.py`
- Quick checks, no keys needed: `python tests.py`
- Look at it: `cd site && python -m http.server 8100`
- Libraries: `pip install -r requirements.txt` (install CPU-only torch first, see `update.yml`)

## Rules
- Small, focused changes. No rewrites without asking.
- `site/` and `cache/` are generated. Never edit or commit them.
- `data/cases.json` is written by the GitHub workflow, so run `git pull` before starting. Never edit it by hand.
- Tokens only through `SATNOGS_TOKEN`, `GROQ_API_KEY` and `HF_TOKEN` in the environment. Never in files, logs or the page.
- All arithmetic stays in Python. The language model picks checks and writes conclusions, and `unsupported_numbers()` must keep guarding it.
- One broken satellite must never stop the site from building.
- Keep fallbacks visible: the page says when it used the simple forecast or fixed rules.
- Keep the pauses and page limits for SatNOGS.
- Page text: plain words, sentence case, UTC times. Check at 390 px wide, in light and dark.
- After finishing something, add a line to `docs/PROGRESS.md`. If a choice was made, add it to `docs/DECISIONS.md`.
