"""Run: python -m unittest discover tests

bot_health.py against a fake GitHub API: one email per failure streak, an
error note counts as a failure, and the weekly table counts sent emails and
warnings.
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot_health  # noqa: E402

BOTS = [{"name": "gold-price-emailer", "workflow": "send-gold.yml"},
        {"name": "fuel-price-emailer", "workflow": "send-fuel.yml"}]


class FakeGitHub:
    """runs: {repo: [(conclusion, [(title, level, message)]), ...]} newest first."""

    def __init__(self, runs):
        self.runs = runs
        self.calls = []

    def __call__(self, path, params=None):
        self.calls.append(path)
        parts = path.split("/")
        repo = parts[2]
        now = datetime.now(timezone.utc)
        if "/workflows/" in path:
            out = []
            for i, (conclusion, _) in enumerate(self.runs[repo]):
                rid = self.run_id(repo, i)
                out.append({"id": rid, "conclusion": conclusion, "check_suite_id": rid,
                            "created_at": (now - timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "html_url": f"https://github.com/o/{repo}/actions/runs/{rid}"})
            page = (params or {}).get("page", 1)
            per = (params or {}).get("per_page", 100)
            return {"workflow_runs": out[(page - 1) * per: page * per]}
        if "/check-suites/" in path:
            rid = int(parts[4])
            return {"check_runs": [{"id": rid, "output": {"annotations_count": len(self.notes(repo, rid))}}]}
        if "/annotations" in path:
            rid = int(parts[4])
            return [{"title": t, "annotation_level": lvl, "message": m} for t, lvl, m in self.notes(repo, rid)]
        if path.endswith("/jobs"):
            return {"jobs": [{"steps": [{"name": "Check out repo", "conclusion": "success"},
                                        {"name": "Generate email", "conclusion": "failure"}]}]}
        raise AssertionError(path)

    def run_id(self, repo, i):
        # Counted from the oldest run, so an id stays the same as newer runs arrive.
        return 1000 * (1 + [b["name"] for b in BOTS].index(repo)) + (len(self.runs[repo]) - i)

    def notes(self, repo, rid):
        i = len(self.runs[repo]) - rid % 1000
        return self.runs[repo][i][1]


OK = ("success", [])
FAIL = ("failure", [])
EMPTY = ("success", [("bot-status", "failure", "Không lấy được giá xăng nào, không gửi email.")])


class AlertTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patches = [
            mock.patch.object(bot_health, "STATE_FILE", os.path.join(self.tmp.name, "state.json")),
            mock.patch.object(bot_health, "load_bots", return_value=("o", BOTS)),
            mock.patch.dict(os.environ, {"GMAIL_ADDRESS": "me@example.com", "GMAIL_APP_PASSWORD": "pw",
                                         "SUMMARY_RECIPIENT": "me@example.com", "GITHUB_ACTIONS": ""}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.sent = []
        p = mock.patch.object(bot_health.botkit, "send_email", side_effect=lambda msg, *a, **k: self.sent.append(msg))
        p.start()
        self.addCleanup(p.stop)

    def run_alert(self, runs):
        fake = FakeGitHub(runs)
        with mock.patch.object(bot_health, "gh", fake), contextlib.redirect_stdout(io.StringIO()):
            bot_health.cmd_alert()
        return fake

    def test_two_failures_in_a_row_send_one_email(self):
        self.run_alert({"gold-price-emailer": [FAIL, FAIL, OK], "fuel-price-emailer": [OK, FAIL]})
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["Subject"], "Bot lỗi 2 lần liền: gold-price-emailer")
        self.assertIn("Generate email", self.sent[0].get_payload()[0].get_payload(decode=True).decode())

    def test_same_streak_is_not_sent_twice(self):
        runs = {"gold-price-emailer": [FAIL, FAIL, OK], "fuel-price-emailer": [OK]}
        self.run_alert(runs)
        runs["gold-price-emailer"].insert(0, FAIL)  # a third failure: same streak
        fake = self.run_alert(runs)
        self.assertEqual(len(self.sent), 1)
        # Runs already judged are not read from GitHub again.
        self.assertEqual(sum("/annotations" in c or "/check-suites/" in c for c in fake.calls), 1)

    def test_new_streak_after_a_good_run_is_sent_again(self):
        runs = {"gold-price-emailer": [FAIL, FAIL, OK], "fuel-price-emailer": [OK]}
        self.run_alert(runs)
        runs["gold-price-emailer"][:0] = [OK]
        self.run_alert(runs)
        runs["gold-price-emailer"][:0] = [FAIL, FAIL]
        self.run_alert(runs)
        self.assertEqual(len(self.sent), 2)

    def test_error_note_counts_as_failure(self):
        self.run_alert({"gold-price-emailer": [OK], "fuel-price-emailer": [EMPTY, EMPTY, OK]})
        self.assertEqual(len(self.sent), 1)
        body = self.sent[0].get_payload()[0].get_payload(decode=True).decode()
        self.assertIn("Không lấy được giá xăng nào", body)

    def test_one_failure_is_quiet(self):
        self.run_alert({"gold-price-emailer": [FAIL, OK], "fuel-price-emailer": [OK]})
        self.assertEqual(self.sent, [])

    def test_missing_gmail_secrets_retry_next_run(self):
        runs = {"gold-price-emailer": [FAIL, FAIL], "fuel-price-emailer": [OK]}
        with mock.patch.dict(os.environ, {"GMAIL_APP_PASSWORD": ""}):
            self.run_alert(runs)
        self.assertEqual(self.sent, [])
        self.run_alert(runs)
        self.assertEqual(len(self.sent), 1)

    def test_dry_run_sends_and_records_nothing(self):
        fake = FakeGitHub({"gold-price-emailer": [FAIL, FAIL], "fuel-price-emailer": [OK]})
        with mock.patch.object(bot_health, "gh", fake), contextlib.redirect_stdout(io.StringIO()):
            bot_health.cmd_alert(dry_run=True)
        self.assertEqual(self.sent, [])
        self.assertEqual(bot_health.load_state()["alerted"], {})


class WeeklyTest(unittest.TestCase):
    def test_counts_sent_failed_and_warnings(self):
        fake = FakeGitHub({
            "gold-price-emailer": [("success", [("bot-sent", "notice", "Giá vàng")]),
                                   ("success", [("bot-sent", "notice", "Giá vàng"),
                                                ("bot-status", "warning", "1/9 nguồn lỗi: SJC.")]),
                                   FAIL],
            "fuel-price-emailer": [("success", [("bot-sent", "notice", "Giá xăng")])],
        })
        since = datetime.now(timezone.utc) - timedelta(days=7)
        with mock.patch.object(bot_health, "gh", fake):
            rows = bot_health.weekly_rows("o", BOTS, since)
        gold = rows[0]
        self.assertEqual(gold["name"], "gold-price-emailer")  # needs a look: listed first
        self.assertEqual((gold["runs"], gold["failed"], gold["sent"], gold["warned"]), (3, 1, 2, 1))
        self.assertIn("SJC", bot_health.status_text(gold))
        self.assertEqual(bot_health.status_text(rows[1]), "bình thường")
        subject, text, html = bot_health.weekly_email("o", rows, since, datetime.now(timezone.utc))
        self.assertIn("1/2 bot cần xem", subject)
        self.assertIn("gold-price-emailer | 3 | 1 | 2 | 1 |", text)


if __name__ == "__main__":
    unittest.main()
