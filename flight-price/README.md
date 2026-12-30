# Giá vé máy bay từ Hà Nội (flight-price/)

For now this bot lives here, in emailer-dashboard; it will move to its own
repo (tuongphanbase/flight-price-emailer) later.

Live pages:
- https://tuongphanbase.github.io/emailer-dashboard/flight-price/ (bảng giá 12 tháng, "Những ngày qua")
- https://tuongphanbase.github.io/emailer-dashboard/flight-price/di-dau.html (Tháng này đi đâu)
- https://tuongphanbase.github.io/emailer-dashboard/flight-price/le-hoi.html (Lịch lễ hội Việt Nam)

Follows the cheapest fares from Hanoi (Nội Bài, HAN) to 10 places in Vietnam
and 21 abroad (`diem-den.json`, written by `tools/make_destinations.py`), for
every month of the next 12 months, all year round.

Once a day, from 5:00 Vietnam time (`.github/workflows/flight-price.yml`),
the bot asks the Travelpayouts (Aviasales) Data API
(`aviasales/v3/grouped_prices`, `group_by=month`, prices in VND) for each
destination: one request per destination, about 31 a day, capped by
`MAX_CALLS`. A refused key or a "too many requests" answer stops the day's
requests at once. It keeps every day's fares in `data/history.csv` (about 400
days) and saves, in this folder:

- `prices.json`: today's fares, each with the fare about a week ago and the
  lowest seen, read by the three pages;
- `chart.json`: the cheapest fare of the next 12 months per destination, day
  by day, drawn by `../botchart.js`;
- `digest.json`: its part of the morning email (config.json, source
  "flights"): the fares that fell `DROP_PERCENT` (default 10%) or more since
  about a week ago.

It sends no email of its own.

**What the prices are.** Aviasales builds them from what its users searched
recently (the API keeps them up to 7 days), so they are a guide, not a quote:
some months have no fare, and the fare at the airline can differ. Each fare
records whether it is one way or a return trip (`kind`), the airline, the
stops and the dates; one way and return fares are never compared.

## Setup

1. Get a free API token: sign up at https://www.travelpayouts.com/, then
   Profile -> API token.
2. Add it as the secret `TRAVELPAYOUTS_TOKEN` of this repo (Settings ->
   Secrets and variables -> Actions). Without it the bot saves one line saying
   so and warns; the run does not fail.
3. Optional **Variables**: `DROP_PERCENT`, `MAX_CALLS`, `MARKET` (Aviasales
   market such as `vn`).

## The other two pages

- **Tháng này đi đâu** (`di-dau.html`): for a month, each place's average
  weather (high, low, rain, rainy days, sunshine), whether it is typhoon or
  busy season, and that month's cheapest fare. The averages (`khi-hau.json`)
  come from Open-Meteo's historical weather API (2016–2025, CC BY 4.0), built
  by `tools/build_climate.py` in the workflow `flight-price-climate.yml` when
  the destinations change. The season notes in `diem-den.json` are written
  from general knowledge and marked as not checked.
- **Lịch lễ hội** (`le-hoi.html`): major festivals by lunar date
  (`le-hoi.json`, dates from Wikipedia's list of traditional festivals in
  Vietnam; three more marked "chưa kiểm"), turned into the next solar dates
  with `amlich.js` (a copy of the one in the am-lich repo), with the nearest
  tracked airport and that month's fare.

## Tests

```
python -m unittest tests.test_flight_price     # from the repo root
cd flight-price && node --test test/*.test.js
```

Offline; `tests/fixtures/flight_grouped_prices_sample.json` is a hand-made
sample in the shape of the API's documented answer.
