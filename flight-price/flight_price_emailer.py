#!/usr/bin/env python3
"""Flight prices from Hanoi (HAN) to places in Vietnam and abroad.

Once a day (the first scheduled run from 5:00 Vietnam time) the bot asks the
Travelpayouts (Aviasales) Data API for the cheapest fare found for each month
of the next 12 months, one request per destination (about 30 a day). It keeps
every day's prices in data/history.csv, so the status page shows how a fare
moved, and saves:

(For now in tuongphanbase/emailer-dashboard, folder flight-price/; the files
below are in that folder.)

- prices.json       the fares of today, with the fare a week ago and the
                    lowest seen, for the pages (bảng giá, Tháng này đi đâu,
                    Lịch lễ hội);
- chart.json        "Những ngày qua": the cheapest fare of the next 12 months
                    for each destination, day by day (botchart);
- digest.json       its part of emailer-dashboard's morning email: the fares
                    that fell clearly (DROP_PERCENT, default 10%) since a
                    week ago.

It sends no email of its own.

The prices are not live quotes: Aviasales builds them from what its users
searched in the last days (cached up to 7 days), so a month can be missing and
the fare at the airline can differ. Each fare says whether it is one way or a
return trip, the airline, stops and the day it was found.

Needs the secret TRAVELPAYOUTS_TOKEN (free: sign up at travelpayouts.com,
Profile -> API token). Without it the bot saves a line saying so and stops.

    python flight-price/flight_price_emailer.py digest
"""
import csv
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
# For now the bot lives in emailer-dashboard/flight-price/, next to the
# originals of botkit.py and botchart.py one folder up.
sys.path.insert(0, os.path.dirname(HERE))

import botchart  # noqa: E402
import botkit  # noqa: E402

DEST_FILE = os.path.join(HERE, "diem-den.json")
HISTORY_FILE = os.path.join(HERE, "data", "history.csv")
PRICES_FILE = os.path.join(HERE, "prices.json")
CHART_FILE = os.path.join(HERE, "chart.json")
DIGEST_FILE = os.path.join(HERE, "digest.json")
DAILY_FILE = os.path.join(HERE, "data", "daily_done.json")

API_URL = "https://api.travelpayouts.com/aviasales/v3/grouped_prices"
AVIASALES = "https://www.aviasales.com"
PAGE_URL = "https://tuongphanbase.github.io/emailer-dashboard/flight-price/"
CURRENCY = "vnd"
MONTHS_AHEAD = 12
KEEP_DAYS = 400  # history kept, a bit more than a year
FIELDS = ["date", "dest", "month", "price", "kind", "airline", "transfers", "depart", "return"]


def env_int(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


def env_float(name, default):
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return default


def load_destinations(path=None):
    path = path or DEST_FILE
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["origin"], data["destinations"]


def month_keys(today, n=MONTHS_AHEAD):
    """This month and the next n-1, as YYYY-MM."""
    y, m = today.year, today.month
    keys = []
    for _ in range(n):
        keys.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return keys


# --- The API ----------------------------------------------------------------------


def parse_grouped(payload, today):
    """A grouped_prices answer -> {YYYY-MM: fare} for the next 12 months.

    The answer is {"success": true, "data": {"2027-01": {...}, ...}} (a list is
    accepted too). A fare departing before today is dropped."""
    if not isinstance(payload, dict) or payload.get("success") is False:
        raise ValueError(str((payload or {}).get("error") or "answer without data"))
    data = payload.get("data") or {}
    items = data.values() if isinstance(data, dict) else data
    wanted = set(month_keys(today))
    out = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        depart = str(item.get("departure_at") or "")
        try:
            price = int(round(float(item.get("price"))))
        except (TypeError, ValueError):
            continue
        month = depart[:7]
        if month not in wanted or price <= 0 or depart[:10] < today.isoformat():
            continue
        ret = str(item.get("return_at") or "")
        fare = {
            "price": price,
            "kind": "khu-hoi" if ret else "mot-chieu",
            "airline": str(item.get("airline") or ""),
            "transfers": int(item.get("transfers") or 0),
            "depart": depart[:10],
            "return": ret[:10],
        }
        link = str(item.get("link") or "")
        if link.startswith("/"):
            fare["link"] = AVIASALES + link
        if month not in out or price < out[month]["price"]:
            out[month] = fare
    return out


class StopAll(Exception):
    """The token is refused or we are rate limited: ask no more today."""


def fetch_route(origin, dest, token, today, get=None):
    import requests
    params = {"origin": origin, "destination": dest, "group_by": "month", "currency": CURRENCY}
    market = os.environ.get("MARKET")
    if market:
        params["market"] = market
    headers = {"X-Access-Token": token, "Accept-Encoding": "gzip, deflate"}
    try:
        resp = (get or botkit.http_get)(API_URL, params=params, headers=headers, timeout=30,
                                        attempts=2, wait=10, label=f"{origin}-{dest}")
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else 0
        if status in (401, 403):
            raise StopAll(f"Travelpayouts từ chối khóa (HTTP {status})") from e
        if status == 429:
            raise StopAll("Travelpayouts báo gọi quá nhiều (HTTP 429)") from e
        raise
    payload = resp.json()
    currency = str(payload.get("currency") or CURRENCY).lower()
    if currency != CURRENCY:
        raise ValueError(f"giá trả về bằng {currency.upper()}, không phải VND")
    return parse_grouped(payload, today)


# --- History ------------------------------------------------------------------------


def read_history(path=None):
    path = path or HISTORY_FILE
    rows = []
    try:
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                try:
                    r["price"] = int(r["price"])
                except (KeyError, ValueError, TypeError):
                    continue
                rows.append(r)
    except FileNotFoundError:
        pass
    return rows


def write_history(rows, path=None):
    path = path or HISTORY_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["date"], r["dest"], r["month"]))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def merge_today(history, today, fares, keep_days=KEEP_DAYS):
    """Replace today's rows of the destinations fetched today, drop old rows."""
    day = today.isoformat()
    cutoff = (today - timedelta(days=keep_days)).isoformat()
    kept = [r for r in history if r["date"] >= cutoff and not (r["date"] == day and r["dest"] in fares)]
    for dest, months in fares.items():
        for month, fare in months.items():
            kept.append({"date": day, "dest": dest, "month": month, **{k: fare[k] for k in FIELDS[3:]}})
    return kept


def reference(history, dest, month, kind, today, days=7):
    """The fare to compare today's with: the newest one at least `days` old,
    else the oldest one before today (same route, month and kind)."""
    day = today.isoformat()
    week = (today - timedelta(days=days)).isoformat()
    same = sorted((r for r in history if r["dest"] == dest and r["month"] == month
                   and r["kind"] == kind and r["date"] < day), key=lambda r: r["date"])
    if not same:
        return None
    old = [r for r in same if r["date"] <= week]
    return old[-1] if old else same[0]


def lowest(history, dest, month, kind):
    vals = [r["price"] for r in history if r["dest"] == dest and r["month"] == month and r["kind"] == kind]
    return min(vals) if vals else None


# --- What is saved -------------------------------------------------------------------


KIND_WORD = {"mot-chieu": "một chiều", "khu-hoi": "khứ hồi"}


def vnd(n):
    return f"{botchart.fmt(n)} đ"


def month_word(key):
    y, m = key.split("-")
    return f"tháng {int(m)}/{y}"


def build_prices(origin, dests, fares, history, today, errors, now):
    out = []
    for d in dests:
        months = {}
        for month, fare in sorted((fares.get(d["code"]) or {}).items()):
            ref = reference(history, d["code"], month, fare["kind"], today)
            low = lowest(history, d["code"], month, fare["kind"])
            months[month] = {**fare,
                             "week_ago": ref["price"] if ref else None,
                             "week_ago_date": ref["date"] if ref else None,
                             "lowest": low if low is not None else fare["price"]}
        out.append({"code": d["code"], "name": d["name"], "country": d["country"],
                    "group": d["group"], "months": months,
                    "error": errors.get(d["code"], "")})
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "date": today.isoformat(),
        "origin": origin,
        "currency": "VND",
        "months": month_keys(today),
        "source": "Travelpayouts (Aviasales) Data API: giá rẻ nhất người dùng Aviasales tìm được gần đây, không phải giá đặt chỗ trực tiếp.",
        "destinations": out,
    }


def find_drops(prices, threshold):
    drops = []
    for d in prices["destinations"]:
        for month, f in d["months"].items():
            ref = f.get("week_ago")
            if ref and f["price"] <= ref * (1 - threshold / 100):
                drops.append({"dest": d, "month": month, "fare": f,
                              "pct": round((f["price"] - ref) / ref * 100, 1)})
    drops.sort(key=lambda x: x["pct"])
    return drops


def chart_panels(dests, history, today):
    """One row per destination: the cheapest fare of the next 12 months, by day."""
    panels = []
    for d in dests:
        by_day = {}
        for r in history:
            if r["dest"] != d["code"]:
                continue
            if r["date"] not in by_day or r["price"] < by_day[r["date"]]:
                by_day[r["date"]] = r["price"]
        p = botchart.panel(f"Hà Nội → {d['name']}", sorted(by_day.items()), unit=" đ",
                           days=90, today=today, good="down")
        if p:
            panels.append(p)
    return panels


def digest_section(prices, drops, fetched, threshold, history_days):
    blocks, text = [], []
    if drops:
        rows = []
        for x in drops[:8]:
            f = x["fare"]
            stops = "bay thẳng" if f["transfers"] == 0 else f"{f['transfers']} điểm dừng"
            rows.append([
                [f"Hà Nội → {x['dest']['name']}", f.get("link") or PAGE_URL],
                f"{month_word(x['month'])}, {KIND_WORD[f['kind']]}",
                vnd(f["price"]),
                x["pct"],
            ])
            text.append(f"- Hà Nội → {x['dest']['name']}, {month_word(x['month'])}: {vnd(f['price'])} "
                        f"({KIND_WORD[f['kind']]}, {f['airline']}, {stops}), {botchart.signed(x['pct'], 1)}% so với {f['week_ago_date']}")
        blocks.append({"type": "table", "good": "down",
                       "caption": f"Giá giảm từ {botchart.fmt(threshold)}% so với khoảng một tuần trước",
                       "columns": [{"label": "Chặng", "kind": "link"}, {"label": "Tháng bay", "kind": "text"},
                                   {"label": "Giá rẻ nhất", "kind": "text"}, {"label": "Đổi", "kind": "change"}],
                       "rows": rows})
        if len(drops) > 8:
            text.append(f"Và {len(drops) - 8} chặng khác giảm, xem trên trang.")
    elif history_days < 2:
        text.append("Bot mới bắt đầu lưu giá; cần vài ngày mới so được giá lên xuống.")
    else:
        text.append(f"Không chặng nào giảm từ {botchart.fmt(threshold)}% so với khoảng một tuần trước.")
    note = (f"Giá tham khảo bằng VND, lấy {fetched} chặng từ dữ liệu tìm kiếm của Aviasales, "
            "chưa phải giá đặt chỗ; mỗi dòng ghi một chiều hay khứ hồi.")
    return {"blocks": blocks, "text": text, "note": note, "link": ["Bảng giá 12 tháng tới", PAGE_URL]}


def run_digest(today=None, now=None, get=None):
    now = now or datetime.now(timezone.utc)
    today = today or botkit._local_now(now).date()
    origin, dests = load_destinations()
    token = (os.environ.get("TRAVELPAYOUTS_TOKEN") or "").strip()
    if not token:
        print("::warning::TRAVELPAYOUTS_TOKEN is not set, so no prices were fetched. "
              "Add it in Settings -> Secrets and variables -> Actions.")
        botkit.save_digest(text=["Chưa có khóa TRAVELPAYOUTS_TOKEN nên bot chưa lấy giá vé."],
                           link=["Cách thêm khóa", "https://github.com/tuongphanbase/emailer-dashboard/tree/main/flight-price#readme"],
                           path=DIGEST_FILE, now=now)
        botkit.mark_daily_done(DAILY_FILE)
        return 0

    max_calls = env_int("MAX_CALLS", 40)
    threshold = env_float("DROP_PERCENT", 10)
    fares, errors, stop = {}, {}, ""
    for i, d in enumerate(dests):
        code = d["code"]
        if stop:
            errors[code] = stop
            continue
        if i >= max_calls:
            errors[code] = f"quá giới hạn {max_calls} lượt gọi mỗi ngày"
            continue
        try:
            fares[code] = fetch_route(origin, code, token, today, get=get)
            print(f"{origin}-{code}: {len(fares[code])} tháng có giá")
        except StopAll as e:
            stop = str(e)
            errors[code] = stop
            print(f"{origin}-{code}: {stop}; no more requests today", file=sys.stderr)
        except Exception as e:  # noqa: BLE001  one bad route must not stop the rest
            errors[code] = f"lỗi: {type(e).__name__}"
            print(f"{origin}-{code}: {type(e).__name__}: {e}", file=sys.stderr)

    history = merge_today(read_history(), today, fares)
    if fares:
        write_history(history)
    prices = build_prices(origin, dests, fares, history, today, errors, now)
    botkit.save_json(PRICES_FILE, prices, indent=1, trailing_newline=True)
    botchart.save_page(CHART_FILE, chart_panels(dests, history, today),
                       note="Mỗi dòng là giá rẻ nhất trong 12 tháng tới của chặng đó, theo ngày lấy giá.")
    days = len({r["date"] for r in history})
    section = digest_section(prices, find_drops(prices, threshold), len(fares), threshold, days)
    if stop:
        section["text"].append(f"Hôm nay dừng sớm: {stop}.")
    botkit.save_digest(path=DIGEST_FILE, now=now, **section)
    botkit.mark_daily_done(DAILY_FILE)
    if not fares:
        print("::warning::No route answered today.")
    return 0


def main(argv):
    if argv[1:2] == ["digest"]:
        return run_digest()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
