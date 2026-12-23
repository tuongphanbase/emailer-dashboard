#!/usr/bin/env python3
"""Watch the emailer bots' GitHub Actions runs and email about them.

    python bot_health.py alert           # email once when a bot fails twice in a row
    python bot_health.py weekly          # email the weekly status table
    python bot_health.py alert --dry-run # print what would be sent, send nothing

A run counts as failed when GitHub marks it failed (or timed out), or when the
bot left an error note on it: an annotation titled "bot-status" at level
error, which a bot writes when it got nothing and sent no email.

alert: when a bot's last two finished runs both failed, one short email goes
to SUMMARY_RECIPIENT (the morning summary's recipient). The state file
remembers that this failure streak was reported, so nothing more is sent
until the bot has a good run again and then fails twice more.

weekly: one table over the last 7 days, per bot: runs, failed runs, emails
sent (the "bot-sent" notices that botkit.send_email leaves on each run since
23/12/2026), runs with a "bot-status" warning (a source failed or blocked the
bot) and the latest such warning.

Settings: GMAIL_ADDRESS, GMAIL_APP_PASSWORD, SUMMARY_RECIPIENT (to send),
GH_READ_TOKEN or GITHUB_TOKEN (GitHub API), HEALTH_STATE_FILE (default
state/bot_health.json), DASHBOARD_URL, TIMEZONE.
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

import requests

import botkit

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(HERE, "config.json")
STATE_FILE = os.environ.get("HEALTH_STATE_FILE") or "state/bot_health.json"
TZ = ZoneInfo(os.environ.get("TIMEZONE") or "Asia/Ho_Chi_Minh")
API = "https://api.github.com"

FAILED_CONCLUSIONS = {"failure", "timed_out", "startup_failure"}
STREAK = 2              # failed runs in a row before an email
RECENT_RUNS = 10        # runs looked at per bot for a streak
SENT_COUNTED_SINCE = datetime(2026, 12, 23, tzinfo=timezone.utc)
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"


# --- GitHub ---------------------------------------------------------------------

def gh(path, params=None):
    """GET a GitHub API path as JSON. Waits once (up to 15 minutes) for the
    rate limit to reset instead of failing a whole report on it."""
    token = os.environ.get("GH_READ_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(2):
        resp = requests.get(f"{API}/{path}", headers=headers, params=params, timeout=30)
        limited = resp.status_code in (403, 429) and resp.headers.get("x-ratelimit-remaining") == "0"
        if limited and attempt == 0:
            reset = int(resp.headers.get("x-ratelimit-reset") or 0)
            wait = min(max(reset - time.time(), 0) + 5, 900)
            print(f"GitHub rate limit reached, waiting {wait:.0f}s ...", file=sys.stderr)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return resp.json()


def load_bots():
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg["owner"], [r for r in cfg.get("repos", []) if r.get("workflow")]


def finished_runs(owner, bot, *, since=None, limit=RECENT_RUNS):
    """The bot's main workflow runs that have finished, newest first."""
    params = {"status": "completed", "per_page": min(limit, 100)}
    if since:
        params["created"] = ">=" + since.strftime("%Y-%m-%dT%H:%M:%SZ")
    runs, page = [], 1
    while len(runs) < limit:
        data = gh(f"repos/{owner}/{bot['name']}/actions/workflows/{bot['workflow']}/runs",
                  {**params, "page": page})
        batch = data.get("workflow_runs", [])
        runs += batch
        if len(batch) < params["per_page"]:
            break
        page += 1
    return runs[:limit]


def run_notes(owner, repo, run):
    """The notes a bot left on a run: {"error": [...], "warning": [...], "sent": n}."""
    notes = {"error": [], "warning": [], "sent": 0}
    if not run.get("check_suite_id"):
        return notes
    suite = gh(f"repos/{owner}/{repo}/check-suites/{run['check_suite_id']}/check-runs")
    for check in suite.get("check_runs", []):
        if not (check.get("output") or {}).get("annotations_count"):
            continue
        for a in gh(f"repos/{owner}/{repo}/check-runs/{check['id']}/annotations"):
            title, level = a.get("title"), a.get("annotation_level")
            if title == "bot-sent":
                notes["sent"] += 1
            elif title == "bot-status" and level == "failure":
                notes["error"].append(a.get("message", ""))
            elif title == "bot-status" and level == "warning":
                notes["warning"].append(a.get("message", ""))
    return notes


def failed_step(owner, repo, run):
    """Name of the first failed step of a run, or None."""
    try:
        jobs = gh(f"repos/{owner}/{repo}/actions/runs/{run['id']}/jobs").get("jobs", [])
    except requests.RequestException:
        return None
    for job in jobs:
        for step in job.get("steps", []):
            if step.get("conclusion") == "failure":
                return step.get("name")
    return None


def verdict(run, notes):
    """(failed, why) for one run."""
    if run.get("conclusion") in FAILED_CONCLUSIONS:
        return True, None
    if notes["error"]:
        return True, " ".join(notes["error"])
    return False, None


def local_time(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ).strftime("%H:%M %d/%m")
    except (AttributeError, ValueError):
        return "?"


# --- State ----------------------------------------------------------------------

def load_state():
    state = botkit.load_json(STATE_FILE, default=None) or {}
    state.setdefault("alerted", {})
    state.setdefault("runs", {})
    return state


def cached_verdict(state, owner, repo, run):
    """verdict() for a finished run, remembered in the state so each run's
    notes are read from GitHub only once."""
    key = str(run["id"])
    if key not in state["runs"]:
        failed, why = verdict(run, run_notes(owner, repo, run))
        state["runs"][key] = {"failed": failed, "why": why, "at": run.get("created_at")}
    entry = state["runs"][key]
    return entry["failed"], entry["why"]


def prune_runs(state, days=14):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    state["runs"] = {k: v for k, v in state["runs"].items() if (v.get("at") or "") >= cutoff}


# --- Failure alerts --------------------------------------------------------------

def failure_streak(state, owner, bot):
    """The bot's newest runs that failed in a row, newest first, each as
    (run, why). Stops at the first run that did not fail."""
    streak = []
    for run in finished_runs(owner, bot):
        failed, why = cached_verdict(state, owner, bot["name"], run)
        if not failed:
            break
        streak.append((run, why))
    return streak


def check_streaks(state, owner, bots):
    """Bots that just reached STREAK failed runs in a row and weren't reported
    for this streak yet: [(bot, streak)]. Bots whose newest run went fine are
    dropped from state["alerted"], so their next streak is reported again."""
    new = []
    for bot in bots:
        name = bot["name"]
        try:
            streak = failure_streak(state, owner, bot)
        except requests.RequestException as e:
            print(f"{name}: could not read its runs ({e})", file=sys.stderr)
            continue
        if len(streak) < STREAK:
            state["alerted"].pop(name, None)
            continue
        first_failed = str(streak[-1][0]["id"])
        if state["alerted"].get(name, {}).get("first_failed_run") == first_failed:
            continue
        # A streak longer than the runs looked at keeps its oldest run id
        # shifting; it is still the same streak if the bot was reported and
        # has had no good run since.
        if name in state["alerted"] and len(streak) >= RECENT_RUNS:
            continue
        new.append((bot, streak))
    return new


def alert_email(owner, items, steps):
    """(subject, text, html) for the bots in items = [(bot, streak)]."""
    dashboard = os.environ.get("DASHBOARD_URL") or f"https://{owner}.github.io/emailer-dashboard/"
    names = [bot["name"] for bot, _ in items]
    subject = (f"Bot lỗi {STREAK} lần liền: {names[0]}" if len(names) == 1
               else f"{len(names)} bot lỗi {STREAK} lần liền: {', '.join(names)}")
    text, rows = [subject, ""], []
    for bot, streak in items:
        run, why = streak[0]
        reason = shorten(why, 300) if why else (f"lỗi ở bước \"{steps[bot['name']]}\"" if steps.get(bot["name"]) else "workflow báo lỗi")
        link = run.get("html_url") or f"https://github.com/{owner}/{bot['name']}/actions"
        count = f"{len(streak)}+" if len(streak) >= RECENT_RUNS else str(len(streak))
        text += [f"- {bot['name']}: {count} lần chạy lỗi liền, lần gần nhất {local_time(run.get('created_at'))}.",
                 f"  {reason}", f"  {link}"]
        rows.append(
            f'<tr><td style="padding:8px 10px; border-top:1px solid #E6E8EB;"><a href="{escape(link)}" '
            f'style="color:#3B5BDB; text-decoration:none; font-weight:600;">{escape(bot["name"])}</a></td>'
            f'<td style="padding:8px 10px; border-top:1px solid #E6E8EB; text-align:right;">{count}</td>'
            f'<td style="padding:8px 10px; border-top:1px solid #E6E8EB;">{escape(local_time(run.get("created_at")))}</td>'
            f'<td style="padding:8px 10px; border-top:1px solid #E6E8EB;">{escape(reason)}</td></tr>')
    text += ["", "Email này gửi một lần cho mỗi đợt lỗi; bot chạy tốt lại rồi lỗi tiếp thì mới báo lần nữa.",
             f"Bảng điều khiển: {dashboard}"]
    html = f"""\
<html><head><meta charset="utf-8"></head><body style="margin:0; padding:24px 12px; background:#F4F5F7; font-family:{FONT}; color:#1D2129;">
<div style="max-width:640px; margin:0 auto; background:#FFFFFF; border:1px solid #E6E8EB; border-radius:8px; padding:18px 20px;">
<div style="font-size:18px; font-weight:600; color:#C92A2A;">{escape(subject)}</div>
<table role="presentation" cellpadding="0" cellspacing="0" style="width:100%; border-collapse:collapse; margin-top:12px; font-size:13px;">
<tr style="color:#596170; text-align:left;"><th style="padding:6px 10px;">Bot</th><th style="padding:6px 10px; text-align:right;">Lỗi liền</th><th style="padding:6px 10px;">Lần gần nhất</th><th style="padding:6px 10px;">Lý do</th></tr>
{''.join(rows)}
</table>
<p style="font-size:12px; color:#6E7581; margin:14px 0 0;">Email này gửi một lần cho mỗi đợt lỗi; bot chạy tốt lại rồi lỗi tiếp thì mới báo lần nữa.
Xem <a href="{escape(dashboard)}" style="color:#3B5BDB;">bảng điều khiển</a>.</p>
</div></body></html>"""
    return subject, "\n".join(text), html


def cmd_alert(dry_run=False):
    owner, bots = load_bots()
    state = load_state()
    new = check_streaks(state, owner, bots)
    prune_runs(state)
    if not new:
        print("No bot reached a new failure streak.")
        botkit.save_json(STATE_FILE, state)
        return
    steps = {bot["name"]: failed_step(owner, bot["name"], streak[0][0])
             for bot, streak in new if not streak[0][1]}
    subject, text, html = alert_email(owner, new, steps)
    print(text)
    if dry_run:
        print("Dry run: nothing sent, nothing recorded.")
        botkit.save_json(STATE_FILE, state)
        return
    if not send(subject, text, html):
        botkit.save_json(STATE_FILE, state)  # unreported: tried again next run
        return
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for bot, streak in new:
        state["alerted"][bot["name"]] = {"first_failed_run": str(streak[-1][0]["id"]), "at": now}
    botkit.save_json(STATE_FILE, state)


# --- Weekly report ----------------------------------------------------------------

def bot_week(owner, bot, since):
    """One bot's numbers for the report."""
    runs = finished_runs(owner, bot, since=since, limit=500)
    row = {"name": bot["name"], "runs": len(runs), "failed": 0, "sent": 0, "warned": 0,
           "warning": None, "error": None, "link": f"https://github.com/{owner}/{bot['name']}/actions"}
    for run in runs:  # newest first
        notes = run_notes(owner, bot["name"], run)
        failed, why = verdict(run, notes)
        row["sent"] += notes["sent"]
        if failed:
            row["failed"] += 1
            if row["error"] is None:
                row["error"] = why or f"workflow lỗi lúc {local_time(run.get('created_at'))}"
        if notes["warning"]:
            row["warned"] += 1
            if row["warning"] is None:
                row["warning"] = " ".join(notes["warning"])
    return row


def weekly_rows(owner, bots, since):
    rows = []
    for bot in bots:
        try:
            rows.append(bot_week(owner, bot, since))
        except requests.RequestException as e:
            rows.append({"name": bot["name"], "runs": None, "failed": None, "sent": None, "warned": None,
                         "warning": None, "error": f"không đọc được ({e})",
                         "link": f"https://github.com/{owner}/{bot['name']}/actions"})
    # Bots that need a look first: failures, then warnings, then no runs at all.
    rows.sort(key=lambda r: (-(r["failed"] or 0) if r["runs"] is not None else -999,
                             -(r["warned"] or 0), r["runs"] or 0))
    return rows


def shorten(text, limit=180):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def status_text(r):
    if r["runs"] is None:
        return r["error"]
    if r["runs"] == 0:
        return "không chạy lần nào"
    bits = []
    if r["failed"]:
        bits.append(f"lỗi gần nhất: {shorten(r['error'])}")
    if r["warning"]:
        bits.append(f"nguồn lỗi/chặn: {shorten(r['warning'])}")
    return "; ".join(bits) or "bình thường"


def weekly_email(owner, rows, since, now):
    dashboard = os.environ.get("DASHBOARD_URL") or f"https://{owner}.github.io/emailer-dashboard/"
    bad = [r for r in rows if r["runs"] is None or r["runs"] == 0 or r["failed"] or r["warned"]]
    period = f"{since.astimezone(TZ).strftime('%d/%m')} - {now.astimezone(TZ).strftime('%d/%m/%Y')}"
    subject = f"Báo cáo tuần các bot email ({period}): " + (f"{len(bad)}/{len(rows)} bot cần xem" if bad
                                                            else "tất cả bình thường")
    sent_note = (f"Số email đếm từ {SENT_COUNTED_SINCE.astimezone(TZ).strftime('%d/%m/%Y')}, ngày bắt đầu ghi lại."
                 if since < SENT_COUNTED_SINCE else "")

    def num(v):
        return "?" if v is None else str(v)

    text = [subject, "", "Bot | Lượt chạy | Lỗi | Email đã gửi | Lượt thiếu nguồn | Ghi chú"]
    cells = []
    for r in rows:
        text.append(f"{r['name']} | {num(r['runs'])} | {num(r['failed'])} | {num(r['sent'])} | "
                    f"{num(r['warned'])} | {status_text(r)}")
        red = r["runs"] is None or r["runs"] == 0 or r["failed"]
        color = "#C92A2A" if red else ("#9A5B06" if r["warned"] else "#1D2129")
        td = 'style="padding:7px 8px; border-top:1px solid #E6E8EB; vertical-align:top;"'
        tdn = 'style="padding:7px 8px; border-top:1px solid #E6E8EB; vertical-align:top; text-align:right;"'
        cells.append(
            f'<tr><td {td}><a href="{escape(r["link"])}" style="color:#3B5BDB; text-decoration:none;">{escape(r["name"])}</a></td>'
            f'<td {tdn}>{num(r["runs"])}</td><td {tdn}>{num(r["failed"])}</td><td {tdn}>{num(r["sent"])}</td>'
            f'<td {tdn}>{num(r["warned"])}</td>'
            f'<td style="padding:7px 8px; border-top:1px solid #E6E8EB; vertical-align:top; color:{color};">{escape(status_text(r))}</td></tr>')
    text += ["", sent_note, f"Bảng điều khiển: {dashboard}"] if sent_note else ["", f"Bảng điều khiển: {dashboard}"]
    th = 'style="padding:6px 8px; text-align:left;"'
    thn = 'style="padding:6px 8px; text-align:right;"'
    html = f"""\
<html><head><meta charset="utf-8"></head><body style="margin:0; padding:24px 12px; background:#F4F5F7; font-family:{FONT}; color:#1D2129;">
<div style="max-width:760px; margin:0 auto; background:#FFFFFF; border:1px solid #E6E8EB; border-radius:8px; padding:18px 20px;">
<div style="font-size:18px; font-weight:600;">Báo cáo tuần các bot email</div>
<div style="font-size:13px; color:#596170; margin-top:2px;">{escape(period)} · {escape(f"{len(bad)}/{len(rows)} bot cần xem" if bad else "Tất cả bot chạy bình thường")}</div>
<div style="overflow-x:auto;">
<table role="presentation" cellpadding="0" cellspacing="0" style="width:100%; min-width:560px; border-collapse:collapse; margin-top:12px; font-size:13px;">
<tr style="color:#596170;"><th {th}>Bot</th><th {thn}>Lượt chạy</th><th {thn}>Lỗi</th><th {thn}>Email đã gửi</th><th {thn}>Thiếu nguồn</th><th {th}>Ghi chú</th></tr>
{''.join(cells)}
</table></div>
<p style="font-size:12px; color:#6E7581; margin:14px 0 0;">"Lỗi": lượt chạy GitHub báo lỗi, hoặc bot không lấy được gì nên không gửi email.
"Thiếu nguồn": lượt chạy vẫn gửi email nhưng có nguồn lỗi hoặc chặn bot. {escape(sent_note)}
Xem <a href="{escape(dashboard)}" style="color:#3B5BDB;">bảng điều khiển</a>.</p>
</div></body></html>"""
    return subject, "\n".join(text), html


def cmd_weekly(dry_run=False):
    owner, bots = load_bots()
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=7)
    rows = weekly_rows(owner, bots, since)
    subject, text, html = weekly_email(owner, rows, since, now)
    print(text)
    if dry_run:
        print("Dry run: nothing sent.")
        return
    send(subject, text, html)


# --- Sending ------------------------------------------------------------------------

def send(subject, text, html):
    """Send to SUMMARY_RECIPIENT. False (with a warning) when the Gmail
    secrets are missing, so the caller can try again next run."""
    sender = os.environ.get("GMAIL_ADDRESS")
    password = os.environ.get("GMAIL_APP_PASSWORD")
    recipient = os.environ.get("SUMMARY_RECIPIENT")
    if not (sender and password and recipient):
        print("::warning::GMAIL_ADDRESS / GMAIL_APP_PASSWORD / SUMMARY_RECIPIENT are not set, so no email was sent.")
        return False
    msg = botkit.build_email(subject, sender, recipient, text, html, charset="utf-8")
    botkit.send_email(msg, sender, password)
    print(f"Sent to {recipient}!")
    return True


def main():
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    if args == ["alert"]:
        cmd_alert(dry_run)
    elif args == ["weekly"]:
        cmd_weekly(dry_run)
    else:
        print(__doc__.strip().splitlines()[0])
        print("Usage: python bot_health.py [alert|weekly] [--dry-run]", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
