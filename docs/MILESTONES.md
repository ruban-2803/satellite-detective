# Milestones

Work from top to bottom. Tick a box only after seeing it work on the real link.

## 0. First code
- [x] Forecast, event detection, detective loop and page
- [x] Site builds itself with one command, with phone and desktop layouts

## 1. My link works on my phone
Follow SETUP.md, Part 1.
- [ ] The link opens on the phone and shows Quetzal-1
- [x] The page says `Forecast: chronos-3-mini`
- [x] A scheduled run has updated the page without me touching it

## 2. The AI detective is on
SETUP.md, Part 2.
- [ ] The October 2020 case is investigated by the language model
- [ ] Its verdict makes sense next to the fixed-rules one (battery ran down during the silence)
- [ ] I know how many tokens one case uses (in the build log)

## 3. Three live satellites
SETUP.md, Part 3.
- [x] `scout` ran, and I picked 3 satellites that are heard daily
- [ ] All 3 appear on the page and update
- [ ] The main signals have readable names, units and roles in `profiles.json`
- [ ] Values were compared with that satellite's own page on dashboard.satnogs.org

**This is the end goal. What follows makes it better.**

## 4. Can I trust it?
- [x] Forecast error compared with the simple average on the same days. If the AI is not better, change the model or drop it
- [ ] 20 cases marked right, wrong or unclear by hand (in `data/marks.json`, see SETUP.md)
- [ ] False alarms counted, and `sensitivity` tuned per satellite
- [x] The results shown on a "How good is it?" page

- [ ] Solar storm levels on the page, and the detective checks them
- [ ] An answer to "do odd readings come more often during solar storms?" (needs at least 8 two-day periods with a storm)

## 5. It tells me
- [x] Past cases kept in the repository and listed on the page
- [ ] A phone message when a new event appears (a Telegram bot, sent from GitHub Actions). The code is ready and needs two secrets, see SETUP.md

## 6. Control from the phone
- [ ] A Refresh button on the page (a small Cloudflare Worker starts the GitHub run, so no key is in the page)
- [ ] Add or remove a satellite from the page, for me only

## 7. Show it to people
- [ ] A short write-up: the problem, the approach, the measured results, the limits
- [ ] Feedback from one CubeSat team or SatNOGS volunteer on whether a case is useful
- [ ] Optional: a public demo on Hugging Face Spaces
