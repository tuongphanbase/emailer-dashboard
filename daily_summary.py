#!/usr/bin/env python3
"""
Daily summary: collect the latest data from every emailer repo into one file,
and email a single morning digest.

    python daily_summary.py collect
        -> runs every source listed in config.json -> "summary_sources" and
           writes data/summary.json (also drawn by the dashboard pages)

    python daily_summary.py send
        -> builds the summary email from data/summary.json and sends it
    python daily_summary.py send --if-due
        -> sends only if today's email has not gone out yet and it is 7:00 or
           later (local time); data/summary_sent.json remembers the day sent

    python daily_summary.py preview
        -> writes the email to email_preview.html without sending it

    python daily_summary.py sources
        -> lists the sources you can use in config.json

Sources live in summary_sources.py and return generic blocks (charts, tiles,
tables, and for the bots' own sections lines and cards; see summary_core.py), so the email and the dashboard draw a new
source without any change. The email's charts are inline PNGs (botchart.py). Each section degrades gracefully if its data
isn't there yet.

Environment:
  GITHUB_OWNER        owner of the emailer repos (default: tuongphanbase)
  GH_READ_TOKEN       optional; a token that can read the emailer repos. Needed
                      once those repos are private (public repos need none).
  GMAIL_ADDRESS, GMAIL_APP_PASSWORD, SUMMARY_RECIPIENT   for `send`
  DASHBOARD_URL       optional link at the bottom of the email
  TIMEZONE            optional, default Asia/Ho_Chi_Minh
"""

import base64
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import escape
from zoneinfo import ZoneInfo

import botchart
import botkit
import summary_sources  # noqa: F401  (registers the sources)
from summary_core import OWNER, SOURCES

TZ = ZoneInfo(os.environ.get("TIMEZONE") or "Asia/Ho_Chi_Minh")
SUMMARY_FILE = os.path.join("data", "summary.json")
CONFIG_FILE = "config.json"
DEFAULT_SOURCES = ["gold", "currency", "stocks", "interest", "fuel", "tech", "phones", "air"]


def load_source_config(path=CONFIG_FILE):
    """[{"id", "source", "title", "icon", "options"}] from config.json -> summary_sources.
    An entry is a source id ("gold") or an object {"source": "csv_history", "id": ..., "title": ..., ...}."""
    try:
        with open(path, encoding="utf-8") as f:
            entries = json.load(f).get("summary_sources") or DEFAULT_SOURCES
    except (OSError, ValueError):
        entries = DEFAULT_SOURCES
    out = []
    for e in entries:
        e = {"source": e} if isinstance(e, str) else dict(e)
        name = e.pop("source", None) or e.get("id")
        if name not in SOURCES:
            print(f"  unknown source {name!r} in {path}; run `python daily_summary.py sources`", file=sys.stderr)
            continue
        reg = SOURCES[name]
        out.append({"id": e.pop("id", name), "source": name, "title": e.pop("title", reg["title"]),
                    "icon": e.pop("icon", reg["icon"]), "options": e})
    return out


def run_source(entry):
    try:
        section = entry["fn"](entry["options"])
    except Exception as e:  # one broken source must not sink the others
        section = {"ok": False, "reason": f"lỗi: {e}"}
    return {"id": entry["id"], "title": entry["title"], "icon": entry["icon"], **section}


def cmd_collect():
    entries = [{**e, "fn": SOURCES[e["source"]]["fn"]} for e in load_source_config()]
    with ThreadPoolExecutor(max_workers=8) as pool:  # sources fetch in parallel
        sections = list(pool.map(run_source, entries))
    for s in sections:
        print(f"  {s['id']}: {'ok' if s.get('ok') else s.get('reason')}")
    summary = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "owner": OWNER, "sections": sections}
    os.makedirs(os.path.dirname(SUMMARY_FILE), exist_ok=True)
    with open(SUMMARY_FILE, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(f"Wrote {SUMMARY_FILE}")


# --- Email --------------------------------------------------------------------

def fmt_num(v, decimals=0):
    if v is None:
        return "—"
    s = f"{v:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")  # Vietnamese style 1.234.567,89


def fmt_change(pct, note=None, good="up"):
    """A change with its colour: green is good news, a fall for things to buy."""
    if pct is None:
        return f'<span style="color:#6E7581;">{escape(note or "—")}</span>'
    if pct:
        colour = "#1A7F4B" if (pct > 0) == (good == "up") else "#C6362B"
        return f'<span style="color:{colour};">{"&#9650;" if pct > 0 else "&#9660;"} {botchart.signed(pct)}%</span>'
    return '<span style="color:#6E7581;">0,00%</span>'


# Email look shared by all the bots: system fonts, neutral greys, one blue accent
# (the same colours as theme.css).
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"
TH = 'style="text-align:left; padding:7px 10px; font-size:12px; color:#596170; font-weight:600; background:#F7F8FA; border-bottom:1px solid #E2E4E8;"'
THR = TH.replace('text-align:left;', 'text-align:right;')
TD = 'style="padding:7px 10px; overflow-wrap:anywhere; font-size:13px; color:#1D2129; border-bottom:1px solid #E2E4E8;"'
TDR = 'style="padding:7px 10px; font-size:13px; color:#1D2129; border-bottom:1px solid #E2E4E8; text-align:right; white-space:nowrap;"'


def email_table(headers, rows, right_cols=()):
    head = "".join(f"<th {THR if i in right_cols else TH}>{escape(h)}</th>" for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f"<td {TDR if i in right_cols else TD}>{c}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border-collapse:collapse; margin:6px 0 4px; border:1px solid #E2E4E8;"><tr>{head}</tr>{body}</table>')


def email_section(title, inner, note=None):
    note_html = f'<div style="font-size:12px; color:#6E7581; margin-top:6px;">{escape(note)}</div>' if note else ""
    return (f'<div style="background:#FFFFFF; border:1px solid #E2E4E8; border-radius:8px; padding:14px 16px; margin:12px 0;">'
            f'<h2 style="margin:0 0 6px; font-size:15px; font-weight:600; color:#1D2129;">{title}</h2>{inner}{note_html}</div>')


def unavailable(s):
    return f'<p style="color:#6E7581; font-size:13px; margin:4px 0;">Chưa có dữ liệu ({escape(s.get("reason", "?"))}).</p>'


def fmt_cell(value, kind, good="up"):
    """One table cell as email HTML, by column kind."""
    if kind == "change":
        return fmt_change(value, good=good)
    if kind == "link":
        text, url = (value + ["", ""])[:2] if isinstance(value, list) else (value, "")
        return f'<a href="{escape(url)}" style="color:#1D2129;">{escape(str(text))}</a>' if url else escape(str(text))
    if kind == "num" and isinstance(value, (int, float)):
        return fmt_num(value, 2 if abs(value) < 1000 and value != int(value) else 0)
    return escape(str(value)) if value not in (None, "") else "—"


CHART_PANELS = 4  # rows per section, so the email stays readable
SAME_LINE_PCT = 0.5  # series this close to one already drawn are named instead


def _same_line(a, b):
    """True when two panels would draw the same line at the same price, such as
    SJC, PNJ and DOJI gold bars."""
    first, second = dict(a["points"]), dict(b["points"])
    days = first.keys() & second.keys()
    if len(days) < 0.8 * max(len(first), len(second)):
        return False
    gap = sum(abs(first[d] - second[d]) for d in days)
    return max(gap / len(days), abs(a["last"] - b["last"])) <= abs(a["last"]) * SAME_LINE_PCT / 100


def section_chart(section):
    """The section's history (chart series, and tiles that carry points) as one
    inline image. Returns botchart.email_chart()'s {"png", "html", "text"}, or
    None when the section has no history to draw."""
    panels = []
    for block in section.get("blocks", []):
        if block["type"] == "chart":
            named = [(s["name"], s["points"]) for s in block["series"]]
        elif block["type"] == "tiles":
            named = [(i["label"], i.get("points") or []) for i in block["items"]]
        else:
            continue
        for name, points in named:
            days = botchart.daily_last(points)
            unit = {"VND": "đ", "AQI": ""}.get(block.get("unit"), block.get("unit") or "")
            whole = all(float(v).is_integer() for _, v in days) or (days and abs(days[-1][1]) >= 1000)
            panels.append(botchart.panel(name, days, unit=unit, decimals=0 if whole else 2,
                                         step=block.get("step", False), good=block.get("good", "up"),
                                         change=block.get("change", True)))
    drawn, same = [], {}
    for panel in botchart.enough(panels):
        twin = next((p for p in drawn if _same_line(p, panel)), None)
        if twin:
            same.setdefault(twin["title"], []).append(panel["title"])
        else:
            drawn.append(panel)
    note = " ".join(f"{', '.join(names)} gần như trùng với {title}." for title, names in same.items())
    return botchart.email_chart(f"chart-{section['id']}", drawn[:CHART_PANELS], note=note) if drawn else None


def block_html(block):
    """Email HTML for one generic block. Chart series are drawn by section_chart()."""
    kind = block["type"]
    if kind == "table":
        cols = block["columns"]
        right = tuple(i for i, c in enumerate(cols) if c["kind"] in ("num", "change"))
        cap = f'<div style="font-size:13px; font-weight:600; color:#596170; margin-top:8px;">{escape(block["caption"])}</div>' if block.get("caption") else ""
        return cap + email_table([c["label"] for c in cols],
                                 [[fmt_cell(v, c["kind"], block.get("good", "up")) for v, c in zip(r, cols)] for r in block["rows"]], right)
    if kind == "tiles":
        return email_table(["", block.get("unit") or "Giá trị", "Thay đổi"],
                           [[escape(i["label"]), fmt_cell(i["value"], "num"), fmt_change(i.get("change_pct"), i.get("note"), block.get("good", "up"))]
                            for i in block["items"]], (1, 2))
    if kind == "lines":
        return lines_html(block)
    if kind == "cards":
        return cards_html(block)
    if kind == "links":
        return links_html(block)
    return ""  # charts: see section_chart()


def links_html(block):
    """A list of links (stories, listings) with a grey note after each. Kept
    light: with every bot in it, the email must stay under the ~100 KB at
    which Gmail cuts a message short."""
    out = []
    for i in block.get("items") or []:
        title, url = escape(str(i.get("title") or "")), escape(str(i.get("url") or ""))
        name = f'<a href="{url}" style="color:#1D2129">{title}</a>' if url else title
        meta = f' <span style="color:#6E7581">· {escape(str(i["meta"]))}</span>' if i.get("meta") else ""
        out.append(f"<li>{name}{meta}</li>")
    head = (f'<div style="font-size:13px;font-weight:600;color:#596170;margin-top:8px">{escape(block["heading"])}</div>'
            if block.get("heading") else "")
    return head + f'<ul style="margin:4px 0;padding-left:18px;font-size:13px;line-height:1.5">{"".join(out)}</ul>'


def lines_html(block):
    """A few lines of text (a bot's digest): "- " lines become a list, a
    "large" block (a verse) is set bigger, line breaks inside a line are kept."""
    big = block.get("size") == "large"
    style = ("font-family:'Times New Roman',Times,'Noto Serif',serif; font-size:18px; line-height:1.55;"
             if big else "font-size:13px; line-height:1.5;")
    out = []
    if block.get("heading"):
        out.append(f'<div style="font-size:13px; font-weight:600; color:#596170; margin-top:8px;">{escape(block["heading"])}</div>')
    bullets = []
    for line in block.get("lines") or []:
        line = str(line)
        if line.startswith("- "):
            bullets.append(f"<li>{escape(line[2:])}</li>")
            continue
        if bullets:
            out.append(f'<ul style="margin:2px 0 4px 18px; padding:0; font-size:13px; line-height:1.5;">{"".join(bullets)}</ul>')
            bullets = []
        out.append(f'<p style="margin:3px 0; color:#1D2129; {style}">{escape(line).replace(chr(10), "<br>")}</p>')
    if bullets:
        out.append(f'<ul style="margin:2px 0 4px 18px; padding:0; font-size:13px; line-height:1.5;">{"".join(bullets)}</ul>')
    return "".join(out)


def cards_html(block):
    """Items with a picture (memes, app icons): one row each, the picture on the left."""
    width = int(block.get("image_width") or 72)
    rows = []
    for i in block.get("items") or []:
        title = escape(str(i.get("title") or ""))
        url = escape(str(i.get("url") or ""))
        name = f'<a href="{url}" style="color:#1D2129;font-weight:600">{title}</a>' if url else title
        meta = f'<br><span style="font-size:12px;color:#6E7581">{escape(str(i["meta"]))}</span>' if i.get("meta") else ""
        image = (f'<img src="{escape(str(i["image"]))}" width="{width}" alt="" style="display:block;width:{width}px;'
                 f'height:auto;border-radius:6px">' if i.get("image") else "")
        pic = f'<a href="{url}">{image}</a>' if image and url else image
        rows.append(f'<tr><td width="{width + 10}" valign="top" style="padding:5px 10px 5px 0">{pic}</td>'
                    f'<td valign="top" style="padding:5px 0;font-size:13px">{name}{meta}</td></tr>')
    return ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border-collapse:collapse;margin:4px 0">{"".join(rows)}</table>')


def build_email(summary):
    """(subject, html, text, images); images go to botkit.build_email(inline_images=...)."""
    parts, text, images = [], [], []
    for s in summary.get("sections", []):
        title = escape(s["title"])  # section icons are not drawn: headings stay plain text
        if s.get("hidden"):  # a weekly bot's section, on the days it has nothing new
            continue
        if not s.get("ok"):
            parts.append(email_section(title, unavailable(s)))
            continue
        chart = section_chart(s)
        inner = "".join(block_html(b) for b in s.get("blocks", []))
        if chart:
            inner = chart["html"] + inner
            if chart["png"]:
                images.append((f"chart-{s['id']}", chart["png"], f"{s['id']}.png"))
        if not inner:
            inner = f'<p style="color:#6E7581; font-size:13px; margin:4px 0;">{escape(s.get("empty_text") or "Không có gì mới.")}</p>'
        link = s.get("link")
        if isinstance(link, list) and len(link) == 2 and link[1]:
            inner += (f'<p style="font-size:13px; margin:8px 0 0;"><a href="{escape(str(link[1]))}" '
                      f'style="color:#3B5BDB;">{escape(str(link[0]))}</a></p>')
        note = " · ".join(x for x in (s.get("note"), f"Cập nhật {s['as_of']}" if s.get("as_of") else None) if x)
        parts.append(email_section(title, inner, note or None))
        text += [s["title"].upper()] + [f"  {line}" for line in s.get("text", [])]
        if isinstance(link, list) and len(link) == 2 and link[1]:
            text.append(f"  {link[0]}: {link[1]}")
        text += [f"  {line}" for line in (chart["text"] if chart else [])] + [""]

    now = datetime.now(TZ)
    dashboard = os.environ.get("DASHBOARD_URL") or f"https://{OWNER}.github.io/emailer-dashboard/"
    html = f"""\
<html><head><meta charset="utf-8"></head><body style="margin:0; padding:24px 12px; background:#F4F5F7; font-family:{FONT}; color:#1D2129;">
<div style="max-width:640px; margin:0 auto;">
<div style="font-size:20px; font-weight:600; line-height:1.3; color:#1D2129;">Tổng hợp buổi sáng</div>
<div style="font-size:13px; color:#596170; margin-top:2px;">{now.strftime('%d/%m/%Y')}</div>
{''.join(parts)}
<p style="font-size:12px; color:#6E7581;">Xem biểu đồ: <a href="{escape(dashboard)}" style="color:#3B5BDB;">{escape(dashboard)}</a> ·
<a href="{escape(dashboard)}prices.html" style="color:#3B5BDB;">Giá hôm nay</a></p>
</div></body></html>"""
    subject = f"Tổng hợp buổi sáng - {now.strftime('%d/%m/%Y')}"
    alerts = [s["alert"] for s in summary.get("sections", []) if s.get("ok") and s.get("alert")]
    if alerts:  # a bot failing run after run shows in the inbox, not only inside
        subject += " - " + "; ".join(alerts)
    return subject, html, "\n".join([subject, ""] + text + [f"Biểu đồ: {dashboard}"]), images


SENT_FILE = os.path.join("data", "summary_sent.json")
SEND_FROM_HOUR = 7  # the morning email goes out on the first run from 7:00, local time


def due_today(now=None):
    """True when the morning email for today (local time) is due and not sent
    yet. GitHub runs scheduled workflows hours late or not at all, so every
    scheduled run asks this instead of trusting one fixed cron time: the
    first run from SEND_FROM_HOUR on sends, the rest of the day skip."""
    now = now or datetime.now(TZ)
    sent = botkit.load_json(SENT_FILE, default=None) or {}
    return now.hour >= SEND_FROM_HOUR and sent.get("date") != now.date().isoformat()


def mark_sent(now=None):
    now = now or datetime.now(TZ)
    os.makedirs(os.path.dirname(SENT_FILE), exist_ok=True)
    botkit.save_json(SENT_FILE, {"date": now.date().isoformat(), "at": now.isoformat(timespec="seconds")})


def cmd_send(if_due=False):
    if if_due and not due_today():
        sent = botkit.load_json(SENT_FILE, default=None) or {}
        print(f"Not sending: already sent today ({sent.get('at')})" if sent.get("date") == datetime.now(TZ).date().isoformat()
              else f"Not sending: the morning email goes out from {SEND_FROM_HOUR}:00.")
        return
    sender, app_password, recipient = botkit.require_env(
        "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "SUMMARY_RECIPIENT")

    with open(SUMMARY_FILE, encoding="utf-8") as f:
        summary = json.load(f)
    subject, html, text, images = build_email(summary)

    msg = botkit.build_email(subject, sender, recipient, text, html, charset="utf-8", inline_images=images)
    botkit.send_email(msg, sender, app_password)
    mark_sent()
    print(f"Sent to {recipient}!")


def main():
    args = sys.argv[1:]
    if_due = "--if-due" in args
    args = [a for a in args if a != "--if-due"]
    if len(args) != 1 or args[0] not in ("collect", "send", "preview", "sources") or (if_due and args[0] != "send"):
        print("Usage: python daily_summary.py [collect|send [--if-due]|preview|sources]", file=sys.stderr)
        sys.exit(1)
    if args[0] == "sources":
        for name, reg in SOURCES.items():
            doc = (reg["fn"].__doc__ or "").strip().splitlines()
            print(f"{name:12} {reg['title']}" + (f"  — {doc[0]}" if doc else ""))
    elif args[0] == "collect":
        cmd_collect()
    elif args[0] == "send":
        cmd_send(if_due)
    else:  # write the email to email_preview.html without sending
        with open(SUMMARY_FILE, encoding="utf-8") as f:
            _, html, _, images = build_email(json.load(f))
        for cid, png, _ in images:  # a browser does not know cid: addresses
            html = html.replace(f"cid:{cid}", "data:image/png;base64," + base64.b64encode(png).decode())
        with open("email_preview.html", "w", encoding="utf-8") as f:
            f.write(html)
        print("Wrote email_preview.html")


if __name__ == "__main__":
    main()
