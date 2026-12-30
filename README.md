# Emailer Dashboard

One page to watch all the emailer bots: each one's latest GitHub Actions run,
its status, the last email it sent, and a button to run it now.

## Setup

1. The list of bots is in `config.json`. Add, remove or rename bots there;
   `index.html` never needs editing. Each entry has:
   - `name`: the repo name
   - `category`: `price`, `finance`, `social` or `life`
   - `workflow`: the workflow file name in that repo's `.github/workflows/`
   - `every_days` (optional): for a bot that doesn't run daily, e.g. `7` for
     law-news-emailer, which runs on Monday mornings. The morning email then
     calls it "không chạy lần nào" only after that many days plus one.
2. Publish with GitHub Pages: Settings -> Pages -> Source: `main` branch,
   `/` root. The page will be at
   https://tuongphanbase.github.io/emailer-dashboard/
3. Optional: paste a GitHub token into the **TOKEN** box on the page. It's
   needed for the "run now" button and for higher API rate limits. The token
   is saved only in your own browser.

The "last email" line reads a `latest.json` file from each bot's repo; bots
that don't write one show "no latest.json yet".

## When a bot gets nothing

A bot that fetched nothing no longer sends an empty email. Instead it leaves
a note on its GitHub Actions run, an annotation titled `bot-status`:

```
::error title=bot-status::Không lấy được giá vàng nào (0 dòng), không gửi email.
::warning title=bot-status::2/7 nguồn lỗi: Vietcombank, ACB.
```

- `error`: the run got nothing, so no email went out. The dashboard shows
  **Không có tin** (or **Lỗi** if the run itself failed) in red, with the
  bot's message under its name.
- `warning`: the email went out, but some sources failed. The dashboard
  shows **Thiếu nguồn** in yellow, with the message.

The page reads these notes from the run's check annotations (one or two
extra GitHub API calls per new run; a finished run is looked up once and kept
in the browser). The top line counts the bots that need a look. Bots that
also write `docs/latest.json` (reddit, 9gag, phone prices) still show
**Không gửi email** when its `status` isn't `ok` / `no new ...`.

## Pages

- `index.html` — the bot dashboard, with the **Thị trường** (markets) charts below it
- `prices.html` — **Giá hôm nay**: today's prices on one page, made for phones
- `projects.html` — every website and bot, from `config.json` → `projects`

Every chart and table has a **CSV** button (download the data) and a **Mở rộng**
button (a large view; long tables show all rows there).

## Markets charts and the morning summary email

The **Daily Summary** workflow (`.github/workflows/daily-summary.yml`) runs
`daily_summary.py`:

- **Every 3 hours** it collects the latest data from the emailer repos (gold,
  exchange rates, VN stocks, interest rates, fuel, RAM/SSD/laptop and phone
  prices, air quality) into `data/summary.json`. The dashboard pages draw it.
- **Every morning from 7:00 (Vietnam time)** it also sends one summary email
  with all of the above. GitHub often starts scheduled runs hours late, so
  several morning times are scheduled and the first run from 7:00 sends
  (`daily_summary.py send --if-due`); `data/summary_sent.json` remembers the
  day, so later runs skip. A manual run with "send_email" ticked always sends.
- The email's "Tình trạng các bot" section lists first any bot whose last
  2 or more runs failed in a row (the same rule as `bot_health.py`, looking
  past the last 24 hours), and the subject then says how many.

Since 23/12/2026 five bots leave the daily prices to this email and send
their own only for a big change: gold when a price moved 3% or more since
its last email, interest rates when a rate changed, exchange rates when a
currency moved 1% or more since its last email, VN stocks when VN-Index,
HNX or UPCOM moved 2% or more on the day (once per index and day), and
RAM/SSD/laptop prices when an item got 10% or more cheaper than in its last
email. The thresholds are in each bot's send workflow.

Since 30/12/2026 the other bots send no daily email of their own either: each
one saves its part of the morning email to `docs/digest.json` in its repo
(`botkit.save_digest()` / `botkit.add_digest_items()`), and the `digest`
source puts it in the summary, one section per bot (config.json ->
`summary_sources`): Nông lịch, Lịch âm, Ca dao, Luật mới (only the morning
after the weekly run), Hacker News, the day's new Hanoi house listings, iOS
apps gone free and 9GAG memes. A bot that runs several times a day adds items
as they come, and the email lists those first seen since the last morning
email (`data/summary_sent.json`). A daily bot's file older than 20 hours is
shown as "chưa có bản mới" rather than as today's. Still sent on their own,
as alerts: fuel prices when Petrolimex changes them, air quality when the AQI
reaches the threshold, and phone prices when a watched model reaches its
target or a price drops 10% or more. The dashboard pages leave the digest
sections out; they are for the email.

Secrets (Settings -> Secrets and variables -> Actions):

- `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `SUMMARY_RECIPIENT`: for the email
- `GH_READ_TOKEN`: only needed once the emailer repos are **private**. Create
  a fine-grained token (GitHub Settings -> Developer settings -> Personal
  access tokens) with **Contents: Read-only** on those repos.

This repo itself must stay **public** for GitHub Pages to work on a free
account. `data/summary.json` only contains public market prices.

Sections with no data yet show "chưa có dữ liệu" in both the email and the
charts. Charts fill in as history builds up.

The email has the charts too: up to 4 rows per section with history, as
inline PNGs drawn by `botchart.py` (Gmail removes SVG and scripts).

## Failure alerts and the weekly report

The **Bot Health** workflow (`.github/workflows/bot-health.yml`) runs
`bot_health.py`:

- **Every hour** (`alert`): when a bot's last two finished runs both failed,
  it sends one short email to `SUMMARY_RECIPIENT`: which bot, since when and
  why. A run counts as failed when GitHub marks it failed, or when the bot left
  a `bot-status` error note (it got nothing and sent no email). Each failure
  streak is emailed once; after a good run, the next streak is emailed again.
  The record of reported streaks is on the `bot-health-state` branch.
- **Sunday 18:00 Vietnam time** (`weekly`): one table for the last 7 days, per
  bot: runs, failed runs, emails sent, runs where a source failed or blocked
  the bot, and the latest such note. Emails sent are the `bot-sent` notices
  that `botkit.send_email` leaves on each run, counted from 23/12/2026.

Run it by hand from the Actions tab: pick `alert` or `weekly`; it only prints
the email in the log unless you tick **send**. Same secrets as the morning
email (`GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `SUMMARY_RECIPIENT`).

## Adding a data source

Sources are listed in `config.json` → `summary_sources` and run in parallel.
Each one returns generic **blocks** — `chart`, `tiles` or `table` — and the
email (`daily_summary.py`) and the pages (`markets.js`) draw any block, so a
new source needs no change to either.

- **A CSV history needs no code.** If an emailer saves rows of
  `time,key,value`, add an entry like this:

  ```json
  {"source": "csv_history", "id": "coffee", "title": "Giá cà phê", "icon": "☕",
   "repo": "coffee-price-emailer", "path": "history.csv",
   "key_col": "region", "value_col": "price", "limit": 6, "unit": "VND"}
  ```

- **Anything else:** add a function to `summary_sources.py`:

  ```python
  @source("weather", "Thời tiết", icon="⛅")
  def weather(opt):
      data = json.loads(fetch_file("weather-emailer", "latest.json") or "null")
      if not data:
          return empty("chưa có dữ liệu thời tiết")
      return {"ok": True, "blocks": [table([col("Thành phố"), col("°C", "num")], data["rows"])],
              "text": ["..."]}
  ```

  then add `"weather"` to `summary_sources`. Blocks are described at the top
  of `summary_core.py`.

`python daily_summary.py sources` lists the available sources;
`python -m unittest discover tests` runs the tests.

To preview the email locally without sending it:
`python daily_summary.py collect && python daily_summary.py preview`
(writes `email_preview.html`).

## botkit: code shared by the emailer bots

`botkit.py` holds what every bot used to have its own copy of: sending the
email through Gmail, checking the required environment variables, reading the
email that the `generate` step saved, fetching a page with retries (and the
certifi / `ALLOW_INSECURE_SSL_FALLBACK` TLS handling), and saving state files.

This repo has the original. Each bot repo has an identical `botkit.py` next to
its main script, so each bot still runs on its own. To change something:

1. Edit `botkit.py` here and run `python -m unittest discover tests`.
2. With the bot repos cloned next to this one, run
   `python tools/sync_botkit.py ..` (or `--check` to only see which bots are
   behind). It copies `botkit.py` and `tests/test_botkit.py` into every bot
   and updates the checksum on the first line.
3. Commit and push each repo.

`botchart.py` is shared the same way: it draws the price-history chart in the
emails of the bots listed in `CHART_BOTS` in `tools/sync_botkit.py`, and in the
morning summary. The same command copies it and `tests/test_botchart.py`. It
needs `matplotlib`; without it the emails go out with the numbers in words. It
also holds the number format of the emails (`fmt`, `signed`: 26.056,81), and the
colour rule: green is a rise for things you own, a fall for things you buy.

A bot's copy edited by hand fails that bot's `test_botkit.py` (the checksum no
longer matches), as a reminder to make the change here instead.

Sending retries the connection and login up to 3 times, but never the send
itself, so a dropped connection can't deliver the same email twice.
