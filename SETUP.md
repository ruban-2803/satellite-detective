# Setup

You need a browser and a GitHub account. Nothing is installed on your laptop. After setup, everything can be done from your phone.

## Part 1: Get your web link

1. **Create the repository.** On GitHub choose New repository, name it `satellite-detective`, make it **Public**, and tick "Add a README file".
   Public matters: GitHub's free plan runs and hosts public projects at no cost. Your keys stay secret either way.
2. **Turn on the website.** In the repository open Settings, then Pages. Under Source choose **GitHub Actions**.
3. **Upload the files.** Unzip the project. In the repository choose Add file, Upload files, and drag in everything *inside* the `satellite-detective` folder, then Commit changes.
   - The `.github` folder is hidden on Linux and Mac. Show it with Ctrl+H (Linux) or Cmd+Shift+. (Mac) before dragging.
   - Check that `.github/workflows/update.yml` is there after the upload. If not, choose Add file, Create new file, type that full path as the name, and paste the file's text.
4. **Wait for the first build.** Open the Actions tab. "Update the website" starts by itself. The first run is the slowest, because it downloads the AI model.
5. **Open your link:** `https://YOUR-GITHUB-NAME.github.io/satellite-detective/`
6. **Put it on your phone.** Open the link there and choose "Add to Home screen" in the browser menu.

You should see Quetzal-1. Under the chart it should say `Forecast: chronos-3-mini`. If it says "Simple average, not AI", the reason is in brackets next to it.

**Prefer git?** After step 2:

```bash
git clone https://github.com/YOUR-GITHUB-NAME/satellite-detective.git
cp -a path/to/unzipped/satellite-detective/. satellite-detective/
cd satellite-detective && git add -A && git commit -m "First version" && git push
```

## Part 2: Turn on the AI detective

1. Create a free account at https://console.groq.com. No bank card is needed. Open API Keys and create a key.
2. In the GitHub repository open Settings, Secrets and variables, Actions, New repository secret. Name: `GROQ_API_KEY`. Value: the key.
3. Open Actions, "Update the website", Run workflow.

Done when the detective panel ends with "Investigated by gpt-oss-120b" instead of "fixed rules".

Groq's free plan allows 100 requests a day, about 14 cases. After that the detective uses fixed rules until the next day.

**Instead of Groq:** a Hugging Face token with the permission **Make calls to Inference Providers**, saved as `HF_TOKEN`. Free Hugging Face accounts get no credit for this, so credit has to be bought first. If both secrets exist, Groq is used.

## Part 3: Add live satellites

1. Create a free account at https://db.satnogs.org. Your key is under your avatar, Settings / API Key.
2. Add it as a second repository secret named `SATNOGS_TOKEN`.
3. Open Actions, "Find satellites to watch", Run workflow. SatNOGS allows 6 requests a minute, so it takes up to an hour. When it finishes, open the run: a table lists the satellites that are heard on the most days, and lines you can copy.
4. Pick three. Edit `watchlist.json` on GitHub (pencil icon) and add them inside `"satellites": [ ... ]`, after the Quetzal-1 entry:

```json
,
{ "id": "NORAD-ID", "name": "Satellite name" }
```

5. Commit. The site rebuilds by itself, then about every 3 hours (GitHub decides the exact times, and sometimes skips one).

The charts start with a few days of readings and grow backwards with every update. The first forecasts appear once there are about 5 to 8 days of readings, usually within the first day or two.

### Judge a case
The "How good is it?" page lists every past case with its id. To say whether the detective was right, edit `data/marks.json` on GitHub:

```json
{
  "quetzal1/battery_voltage/2020-10-26": "right",
  "quetzal1/state_charge/2020-10-26": "unclear"
}
```

Use `right`, `wrong`, `unclear` or `false alarm`. The page counts them after the next build.

### Optional: a phone message for new events
1. In Telegram, write to **@BotFather**, send `/newbot`, and copy the token it gives you.
2. Send any message to your new bot. Then write to **@userinfobot** to get your own id number.
3. Add two repository secrets: `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` (your id number).

Only new events on live satellites send a message.

## Part 4: Create the Claude project

1. On claude.ai open Projects, New project, and name it `Satellite Detective`.
2. Choose "Set project instructions" and paste the text from `PROJECT-INSTRUCTIONS.md`.
3. Add these files to the project's knowledge: every `.md` file, plus `build.py`, `ai.py`, `data.py`, `scout.py`, `score.py`, `storms.py`, `notify.py`, `web/index.html`, `web/score.html`, `watchlist.json`, `profiles.json` and both files from `.github/workflows`.
4. Start a chat with: *"Read MILESTONES.md and PROGRESS.md. What is the next step?"*

Files in the project do not update themselves. After a milestone, replace the ones that changed, always including `PROGRESS.md`.

**Never** put a token in a file, a chat or the project knowledge. They belong only in the repository secrets.

## If something goes wrong

| What you see | What to do |
|---|---|
| 404 at your link | Settings, Pages, Source must be "GitHub Actions". Then run the workflow again. |
| A red cross in Actions | Open the run, copy the last 30 lines of the failed step, and paste them into your Claude project. |
| "SatNOGS refused the key" | Create the `SATNOGS_TOKEN` secret again, without spaces. |
| "SatNOGS is limiting downloads" | Nothing. The next update continues where this one stopped. |
| "watchlist.json has a typo" in a failed run | Fix the line it names. The old site stays online until then. |
| "the account has no credit" | Hugging Face has no free credit for free accounts. Use Groq instead, see Part 2. |
| "the free limit is used up for now" | Nothing. The detective uses fixed rules, and tries again in a later update. |
| The page stopped updating | GitHub pauses schedules after 60 days without activity in the repository. Open Actions and press Enable workflow. |
