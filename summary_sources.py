"""The summary's data sources. Each one reads an emailer repo's saved data
and returns a section made of generic blocks (see summary_core.py).

To add a source: write a function here with @source(...), then list its id
in config.json -> "summary_sources". A plain CSV history (time, key, value)
needs no code at all: use the "csv_history" source with options.
"""
import csv
import io
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import summary_core
from summary_core import (HISTORY_DAYS, chart, col, daily_last, empty, fetch_file, fetch_runs,
                          parse_history_csv, pct_change, source, table, tiles)

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
LOCAL_TZ = ZoneInfo(os.environ.get("TIMEZONE") or "Asia/Ho_Chi_Minh")


def _local_time(iso):
    """GitHub's "2026-10-09T07:09:07Z" -> "14:09 09/10" in the email's timezone."""
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(LOCAL_TZ).strftime("%H:%M %d/%m")
    except (AttributeError, ValueError):
        return "?"


# Statuses a bot writes to docs/latest.json when its run did the job or simply had
# nothing new to send. Anything else (e.g. reddit's "blocked by Reddit ...") means the
# run finished green but no email went out, which the run list alone can't show.
QUIET_STATUSES = {"ok", "no new posts", "no new memes"}
STATUS_TEXT = {
    "source failed": "không đọc được nguồn dữ liệu, không gửi được email",
    "blocked by Reddit - API credentials needed":
        "bị Reddit chặn, không gửi được email (cần secret REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET)",
}


def _bot_warning(name, owner):
    """The problem a bot reports about its own last run in docs/latest.json, or None."""
    try:
        text = fetch_file(name, "docs/latest.json", owner=owner)
        status = (json.loads(text) or {}).get("status") if text else None
    except Exception:  # an unreadable status file must not hide the run results
        return None
    return status if status and status not in QUIET_STATUSES else None


STREAK = 2  # failed runs in a row that bot_health.py emails about


def failure_streak(owner, repo):
    """The bot's newest main-workflow runs that failed in a row, newest first,
    as [(run, why)], judged the way bot_health.py judges them (a red run, or a
    green run whose bot left a "bot-status" error note). Stops at the first
    run that did not fail, so a healthy bot costs two or three API calls."""
    import bot_health  # imported here: it needs requests, which the tests patch out
    if not repo.get("workflow"):
        return []
    bot = {"name": repo["name"], "workflow": repo["workflow"]}
    streak = []
    for run in bot_health.finished_runs(owner, bot):
        failed, why = bot_health.verdict(run, bot_health.run_notes(owner, bot["name"], run))
        if not failed:
            break
        streak.append((run, why))
    return streak


def _shorten(text, limit=160):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


@source("health", "Tình trạng các bot", icon="🩺")
def health(opt):
    """Every workflow run of the bots in config.json -> "repos" over the last
    `hours` (default 24): one row per repo, failing repos first. This replaces
    GitHub's one-email-per-failed-run notices with one line a day.
    A repo with "every_days" in config.json (a weekly bot has 7) counts as
    "không chạy lần nào" only when its main workflow has not run in that many
    days plus one; the run and failure counts still cover `hours`.
    Options: hours."""
    hours = int(opt.get("hours", 24))
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    owner = cfg.get("owner")
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=hours)
    rows, bad, errors, streaks = [], 0, [], 0
    for repo in cfg.get("repos", []):
        name = repo["name"]
        every_days = int(repo.get("every_days") or 0)
        look_since = min(since, now - timedelta(days=every_days + 1)) if every_days else since
        try:
            seen = [r for r in fetch_runs(name, look_since, owner=owner) if r.get("status") == "completed"]
        except Exception as e:  # one repo the API refuses must not hide the rest
            errors.append(name)
            rows.append((2, [[name, f"https://github.com/{owner}/{name}/actions"], None, None, f"không đọc được ({e})"]))
            continue
        since_iso = since.strftime("%Y-%m-%dT%H:%M:%SZ")
        runs = [r for r in seen if (r.get("created_at") or "") >= since_iso] if every_days else seen
        failed = [r for r in runs if r.get("conclusion") in ("failure", "timed_out", "startup_failure")]
        main_runs = [r for r in seen if r.get("path", "").endswith("/" + repo.get("workflow", ""))]
        try:
            # Looks past the last `hours` too: a bot that fails every run but
            # runs rarely is the one this line is for.
            streak = failure_streak(owner, repo)
        except Exception as e:  # noqa: BLE001  (the 24-hour view still stands)
            print(f"  health: could not read {name}'s failure streak ({e})")
            streak = []
        if len(streak) >= STREAK:
            run, why = streak[0]
            count = f"{len(streak)}+" if len(streak) >= 10 else str(len(streak))
            status = f"lỗi {count} lần liền, lần gần nhất {_local_time(run.get('created_at'))}"
            if why:
                status += f": {_shorten(why)}"
            link = run.get("html_url") or f"https://github.com/{owner}/{name}/actions"
            rows.append((-1, [[name, link], len(runs), len(failed), status]))
            bad += 1
            streaks += 1
            continue
        if failed:
            latest = failed[0]
            status = f"{latest.get('name', '')} lỗi lúc {_local_time(latest.get('created_at'))}"
            link = latest.get("html_url") or f"https://github.com/{owner}/{name}/actions"
            rank = 0
            bad += 1
        elif not main_runs:
            status, link, rank = "không chạy lần nào", f"https://github.com/{owner}/{name}/actions", 1
            bad += 1
        elif warning := _bot_warning(name, owner):
            status = STATUS_TEXT.get(warning, f"chạy xong nhưng báo lỗi: {warning}")
            link, rank = main_runs[0].get("html_url") or "", 2
            bad += 1
        else:
            status, link, rank = "bình thường", main_runs[0].get("html_url") or "", 3
            if every_days and not [r for r in main_runs if r in runs]:
                every = "tuần" if every_days == 7 else f"{every_days} ngày"
                status += f" (chạy mỗi {every}, lần gần nhất {_local_time(main_runs[0].get('created_at'))})"
        rows.append((rank, [[name, link], len(runs), len(failed), status]))
    rows = [r for _, r in sorted(rows, key=lambda x: x[0])]
    note = (f"{bad} bot cần xem lại" if bad else "Tất cả bot chạy bình thường") + f" · {hours} giờ qua"
    alert = f"{streaks} bot lỗi {STREAK} lần liền trở lên" if streaks else None
    if alert:
        note = f"{alert} · {note}"
    return {"ok": bool(rows) and len(errors) < len(rows), "note": note, "alert": alert,
            "blocks": [table([col("Bot", "link"), col("Lượt chạy", "num"), col("Lỗi", "num"), col("Tình trạng")], rows)],
            "text": [f"{r[0][0]}: {r[3]} ({r[2] or 0}/{r[1] or 0} lỗi)" for r in rows]}


def _num(value):
    """26056.8 -> "26.056,8", 20340 -> "20.340", the way the emails write numbers."""
    if not isinstance(value, (int, float)):
        return str(value)
    return f"{value:,}".removesuffix(".0").translate(str.maketrans(",.", ".,"))


def _signed(value):
    return ("+" if value >= 0 else "") + _num(value)


def _pct_text(pct, note=None):
    """A change for the plain-text email: "+1,5%", or the note / "—" when there is none."""
    return f"{_signed(pct)}%" if pct is not None else (note or "—")


@source("csv_history", "Lịch sử", icon="📈")
def csv_history(opt):
    """Any CSV of time,key,value rows -> tiles with sparklines.
    Options: repo, path, ref, key_col, value_col, time_col, time_format, limit, unit, keys,
    movers, max_move_pct (a bigger 24h change is a price adjustment, not a real move),
    stale_days (keys with no row this many days before the newest row are left out; default 3),
    max_base_age_hours (the 24h change needs a value at most this old; default 96)."""
    text = fetch_file(opt["repo"], opt["path"], ref=opt.get("ref", "main"))
    if not text:
        return empty(f"chưa có {opt['path']}")
    series = parse_history_csv(text, opt["key_col"], opt["value_col"], opt.get("time_col", "timestamp"),
                               opt.get("time_format", "%Y-%m-%d %H:%M"))
    # A key the bot stopped tracking (a stock that left its top-N watchlist) keeps its
    # last old rows in the file. Leave such keys out of the tiles, the movers and the
    # note, or the section shows month-old prices as today's.
    newest = max((p[-1][0] for p in series.values() if p), default=None)
    stale_after = timedelta(days=float(opt.get("stale_days", 3)))
    current = [k for k, p in series.items() if p and p[-1][0] >= newest - stale_after]
    keys = opt.get("keys") or current
    keys = [k for k in keys if k in series][: int(opt.get("limit", 8))]
    digits = int(opt.get("decimals", 2))
    # The 24h change compares with the last value 1 to 4 days back (4 covers a weekend);
    # an older one would show a week's change labelled "24h".
    max_age = float(opt.get("max_base_age_hours", 96))
    changes = {k: pct_change(series[k], max_age_hours=max_age) for k in current}
    # A change no trading day allows means the history holds a price adjustment
    # (bonus shares, split: 28000 -> 28000/1.3), so it is not shown as a move.
    max_move = opt.get("max_move_pct")
    adjusted = [k for k, c in changes.items() if c is not None and max_move is not None and abs(c) > float(max_move)]
    for k in adjusted:
        changes[k] = None
    items = [{"label": k, "value": round(series[k][-1][1], digits), "change_pct": changes.get(k),
              "period": "24h", "points": [[d, round(v, digits)] for d, v in daily_last(series[k])]} for k in keys]
    for i in items:
        if i["label"] in adjusted:
            i["note"] = "điều chỉnh giá"
    as_of = max((series[k][-1][0] for k in keys), default=None)
    out = {"ok": bool(items), "as_of": as_of.strftime("%Y-%m-%d %H:%M") if as_of else None,
           "blocks": [tiles(items, opt.get("unit", ""))],
           "text": [f"{i['label']}: {_num(i['value'])} ({_pct_text(i['change_pct'], i.get('note'))})" for i in items]}
    if adjusted:
        out["note"] = f"Giá đã điều chỉnh (chia, thưởng cổ phiếu), không tính biến động: {', '.join(adjusted)}"
    movers = sorted(((k, c, series[k][-1][1]) for k, c in changes.items() if c is not None),
                    key=lambda m: -abs(m[1]))[: int(opt.get("movers", 0))]
    if movers:
        out["blocks"].append(table([col("Mã"), col("Giá", "num"), col("24 giờ", "change")],
                                   [[k, v, c] for k, c, v in movers], caption="Biến động mạnh nhất"))
    return out


def _gold_vnd(value):
    """gold-price-emailer stores gold in thousands of đồng per lượng (143000 =
    143.000.000 đ); accept full đồng too, in case it is ever stored that way."""
    if value is None:
        return None
    return value * 1000 if value < 10_000_000 else value


@source("gold", "Giá vàng", icon="🪙")
def gold(opt):
    """Gold sell prices from gold-price-emailer's history. Options: owner (the
    GitHub account that runs the bot, if not GITHUB_OWNER), limit."""
    text = fetch_file("gold-price-emailer", "state/price_history.json", ref="gold-price-state",
                      owner=opt.get("owner"))
    if not text:
        return empty("chưa có lịch sử giá vàng")
    history = json.loads(text)  # {date: {"gold": {table_i: {label: sell, in nghìn đồng}}, ...}}
    dates = sorted(history)
    # The latest day can lack the table if that run failed to parse it; use the
    # most recent day that has it.
    latest = next(((history[d].get("gold") or {}).get("table_0") for d in reversed(dates)
                   if (history[d].get("gold") or {}).get("table_0")), {})
    series, rows = [], []
    for label in list(latest)[: int(opt.get("limit", 3))]:
        pts = [[d, _gold_vnd((history[d].get("gold") or {}).get("table_0", {}).get(label))] for d in dates]
        pts = [p for p in pts if p[1] is not None][-HISTORY_DAYS:]
        change = round((pts[-1][1] - pts[-2][1]) / pts[-2][1] * 100, 2) if len(pts) >= 2 and pts[-2][1] else None
        series.append({"name": label, "points": pts})
        rows.append([label, pts[-1][1] if pts else None, change])
    return {"ok": bool(series), "as_of": dates[-1], "note": "Giá bán, VND/lượng",
            "blocks": [chart(series, "VND"),
                       table([col("Sản phẩm"), col("Giá bán (VND)", "num"), col("So với hôm trước", "change")], rows)],
            "text": [f"{r[0]}: {_num(r[1])} đ" for r in rows if r[1]]}


@source("currency", "Tỷ giá", icon="💱")
def currency(opt):
    return csv_history({"repo": "currency-rate-emailer", "path": "rate_history.csv", "key_col": "currency",
                        "value_col": "rate", "unit": "VND", "limit": opt.get("limit", 8), **opt})


@source("stocks", "Chứng khoán", icon="📈")
def stocks(opt):
    return csv_history({"repo": "vn-stock-price-emailer", "path": "price_history.csv", "key_col": "ticker",
                        "value_col": "close", "unit": "VND", "decimals": 0, "limit": opt.get("limit", 8),
                        "movers": 5, "max_move_pct": 15, **opt})  # widest daily band: UPCoM ±15% (HNX ±10%, HOSE ±7%)


@source("fuel", "Giá xăng dầu", icon="⛽")
def fuel(opt):
    """Zone 1 prices from fuel-price-emailer. Its history only gets rows when the
    price table changes, so a price holds until the next row, and the change is
    against the table before. Options: limit."""
    text = fetch_file("fuel-price-emailer", "history.csv")
    series = {k: p for k, p in parse_history_csv(text or "", "product", "price").items() if p}
    if not series:
        return empty("chưa có lịch sử giá xăng dầu")
    newest = max(p[-1][0] for p in series.values())
    today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    items = []
    for name, points in series.items():
        if points[-1][0] != newest:  # no longer in the table
            continue
        days = [[d, round(v)] for d, v in daily_last(points)]
        before, now = days[-2][1] if len(days) > 1 else None, days[-1][1]
        items.append({"label": name, "value": now, "period": "so với kỳ trước", "note": "kỳ đầu",
                      "change_pct": round((now - before) / before * 100, 2) if before else None,
                      "points": days + ([[today, now]] if days[-1][0] < today else [])})
    items = items[: int(opt.get("limit", 6))]
    return {"ok": True, "as_of": newest.strftime("%Y-%m-%d %H:%M"),
            "note": "Giá Vùng 1, đ/lít, thay đổi so với kỳ điều chỉnh trước",
            "blocks": [{**tiles(items, "VND"), "step": True, "good": "down"}],
            "text": [f"{i['label']}: {_num(i['value'])} đ ({_pct_text(i['change_pct'], i['note'])})" for i in items]}


# US AQI levels, with the names air-quality-emailer uses.
AQI_LEVELS = [(50, "Tốt"), (100, "Trung bình"), (150, "Kém"), (200, "Xấu"), (300, "Rất xấu"), (float("inf"), "Nguy hại")]


@source("air", "Chất lượng không khí", icon="🌫️")
def air(opt):
    """The day's highest AQI per city from air-quality-emailer. The last row is
    the forecast for the day the bot last ran."""
    text = fetch_file("air-quality-emailer", "aqi_history.csv")
    series = parse_history_csv(text or "", "city", "aqi", "date", "%Y-%m-%d")
    items = [{"label": city, "value": round(p[-1][1]), "change_pct": None,
              "note": next(name for top, name in AQI_LEVELS if p[-1][1] <= top),
              "points": [[d, round(v)] for d, v in daily_last(p)]} for city, p in series.items() if p]
    if not items:
        return empty("chưa có lịch sử chất lượng không khí")
    return {"ok": True, "as_of": max(i["points"][-1][0] for i in items),
            "note": "AQI (thang US) cao nhất trong ngày, ngày mới nhất là dự báo",
            "blocks": [{**tiles(items, "AQI"), "change": False, "good": "down"}],
            "text": [f"{i['label']}: AQI {i['value']} ({i['note']})" for i in items]}


# "12 months", "12M", "12 Tháng", "012 tháng"... - each bank labels it differently
TWELVE_MONTHS = re.compile(r"^0*12\s*(m|months?|th[aá]ng)$", re.IGNORECASE)


def _rate(s):
    try:
        return float(str(s).strip().rstrip("%").replace(",", "."))
    except ValueError:
        return None


@source("interest", "Lãi suất", icon="🏦")
def interest(opt):
    text = fetch_file("interest-rate-emailer", "last_rates.json", ref="interest-rate-state")
    if not text:
        return empty("chưa có dữ liệu lãi suất")
    data = json.loads(text)
    banks = []
    for bank, terms in (data.get("commercial_banks") or {}).items():
        t = next((t for t in terms or [] if TWELVE_MONTHS.match(str(t.get("term", "")).strip())), None)
        if t:
            banks.append([bank, _rate(t.get("online")), _rate(t.get("counter"))])
    banks.sort(key=lambda b: b[1] if b[1] is not None else -1, reverse=True)
    central = [[name, re.sub(r"(\d)\.(\d)", r"\1,\2", str(v.get("policy") or "")) or None] for name, v in (data.get("central_banks") or {}).items()]
    blocks = []
    if banks:
        blocks.append(table([col("Ngân hàng"), col("12 tháng online (%)", "num"), col("Tại quầy (%)", "num")],
                            banks[: int(opt.get("limit", 8))], caption="Lãi suất tiết kiệm 12 tháng"))
    if central:
        blocks.append(table([col("Ngân hàng trung ương"), col("Lãi suất điều hành")], central))
    return {"ok": bool(blocks), "blocks": blocks, "text": [f"{b[0]}: {_num(b[1])}%" for b in banks[:6]]}


@source("tech", "Giá RAM / SSD / Laptop", icon="💻")
def tech(opt):
    text = fetch_file("tech-price-mailer", "docs/price_history_latest.csv")
    if not text:
        return empty("chưa có dữ liệu giá linh kiện")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        try:
            change = float((r.get("7 ngày change") or "").strip().rstrip("%").replace("+", ""))
        except ValueError:
            continue
        if change:
            rows.append([[r.get("Item", ""), r.get("Product URL", "")], r.get("Price (VND)", ""), change])
    n = int(opt.get("limit", 5))
    drops = sorted([r for r in rows if r[2] < 0], key=lambda r: r[2])[:n]
    rises = sorted([r for r in rows if r[2] > 0], key=lambda r: -r[2])[:n]
    cols = [col("Sản phẩm", "link"), col("Giá (VND)", "num"), col("7 ngày", "change")]
    blocks = [{**table(cols, x, caption=c), "good": "down"} for x, c in ((drops, "Giảm giá nhiều nhất"), (rises, "Tăng giá nhiều nhất")) if x]
    return {"ok": True, "note": "Thay đổi giá trong 7 ngày", "blocks": blocks,
            "empty_text": None if blocks else "Không có thay đổi giá trong 7 ngày qua.",
            "text": [f"{r[0][0]}: {r[1]} ({_signed(r[2])}%)" for r in drops + rises]}


@source("phones", "Giá điện thoại & máy tính bảng", icon="📱")
def phones(opt):
    text = fetch_file("phone-tablet-price-emailer", "docs/models.json")
    if not text:
        return empty("chưa có dữ liệu giá điện thoại")
    data = json.loads(text)
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    rows = []
    for m in data.get("models", []):
        offers = m.get("offers") or []
        if len(offers) < 2:
            continue
        best = offers[0]
        before = [p for d, p, *_ in m.get("history", []) if d <= week_ago]
        change = round((best["price"] - before[-1]) * 100 / before[-1], 2) if before else None
        rows.append((len(offers), [[m["model"], best.get("url") or ""], best["price"], best["shop_name"], len(offers), change]))
    rows = [r for _, r in sorted(rows, key=lambda x: -x[0])][: int(opt.get("limit", 10))]
    return {"ok": bool(rows), "as_of": data.get("updated_at", "")[:16].replace("T", " "),
            "note": "Model bán ở nhiều cửa hàng nhất, giá rẻ nhất hiện tại",
            "blocks": [{**table([col("Model", "link"), col("Rẻ nhất (VND)", "num"), col("Cửa hàng"),
                              col("Số shop", "num"), col("7 ngày", "change")], rows), "good": "down"}],
            "text": [f"{r[0][0]}: {_num(r[1])} ({r[2]})" for r in rows]}


# --- The bots' own sections (docs/digest.json) -------------------------------------

SENT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "summary_sent.json")


def _parse_utc(text):
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def items_since(now, item_hours=24, sent_file=SENT_FILE):
    """Items first seen after this time go in the email: those since the last
    morning email (data/summary_sent.json), or the last `item_hours` when that
    email is older than two days or unknown."""
    fallback = now - timedelta(hours=item_hours)
    try:
        with open(sent_file, encoding="utf-8") as f:
            last = _parse_utc((json.load(f) or {}).get("at"))
    except (OSError, ValueError):
        last = None
    return last if last and now - timedelta(hours=48) <= last < now else fallback


@source("digest", "Bản tin", icon="📰")
def digest(opt):
    """The section a bot saved in docs/digest.json (botkit.save_digest() or
    botkit.add_digest_items()). Since 30/12/2026 most bots send no email of
    their own and this source puts their news in the morning email.
    Options: repo, path (default docs/digest.json), ref,
    max_age_hours (an older file is not today's news; default 20, so a daily
    bot's file from yesterday morning is too old by 7:00; 0 = no limit, for a
    bot that adds items through the day),
    hide_when_old (true for a weekly bot: no section at all on the other days),
    item_hours (items when the last morning email is unknown; default 24),
    limit (items shown, default 12), layout ("links", a list, or "cards",
    with pictures), image_width (cards; default 72), empty_text,
    private (true for a private bot repo, such as train-price-emailer: it can
    only be read with GH_READ_TOKEN, so without that secret the section is
    left out of the email instead of showing an error)."""
    if opt.get("private") and not summary_core.TOKEN:
        return {**empty("repo riêng tư, cần secret GH_READ_TOKEN"), "digest": True, "hidden": True}
    text = fetch_file(opt["repo"], opt.get("path", "docs/digest.json"), ref=opt.get("ref", "main"))
    hide = bool(opt.get("hide_when_old"))
    data = json.loads(text) if text else None
    if not isinstance(data, dict):
        return {**empty("chưa có docs/digest.json"), "digest": True, "hidden": hide}
    now = datetime.now(timezone.utc)
    generated = _parse_utc(data.get("generated_at"))
    max_age = float(opt.get("max_age_hours", 20))
    as_of = generated.astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M") if generated else None
    if max_age and (not generated or now - generated > timedelta(hours=max_age)):
        return {**empty(f"chưa có bản mới, bản gần nhất lúc {as_of or '?'}"), "digest": True, "hidden": hide}

    blocks = [b for b in data.get("blocks") or [] if isinstance(b, dict) and b.get("type")]
    lines = [str(x) for x in data.get("text") or []]
    since = items_since(now, float(opt.get("item_hours", 24)))
    items = [i for i in data.get("items") or [] if isinstance(i, dict) and i.get("title")
             and (_parse_utc(i.get("seen_at")) or now) > since]
    items.sort(key=lambda i: str(i.get("seen_at") or ""), reverse=True)  # newest first, ranks kept
    limit = int(opt.get("limit", 12))
    shown = items[:limit]
    if shown:
        if opt.get("layout") == "cards":
            blocks.append({"type": "cards", "image_width": int(opt.get("image_width", 72)),
                           "items": [{k: i.get(k) for k in ("title", "url", "meta", "image")} for i in shown]})
        else:  # a short list of links: lighter than a table, so the email stays under Gmail's size limit
            blocks.append({"type": "links", "items": [{k: i.get(k) for k in ("title", "url", "meta")} for i in shown]})
        lines += [f"{i['title']}" + (f" ({i['meta']})" if i.get("meta") else "") + (f" - {i['url']}" if i.get("url") else "")
                  for i in shown]
    note = data.get("note")
    if len(items) > len(shown):
        more = f"và {len(items) - len(shown)} tin khác"
        note = f"{note} · {more}" if note else more
    link = data.get("link") if isinstance(data.get("link"), list) and len(data.get("link")) == 2 else None
    return {"ok": True, "digest": True, "as_of": as_of, "note": note, "link": link, "blocks": blocks,
            "text": lines, "empty_text": opt.get("empty_text") or "Không có tin mới."}
