"""Run: python -m unittest discover tests

The sources read files from GitHub; here fetch_file is replaced by sample
files so the tests run offline.
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import daily_summary  # noqa: E402
import summary_core  # noqa: E402
import summary_sources  # noqa: E402

today = date.today()
d = lambda n: (today - timedelta(days=n)).isoformat()  # noqa: E731

FILES = {
    ("gold-price-emailer", "state/price_history.json"): json.dumps({
        # Stored in thousands of đồng, as gold-price-emailer does.
        d(2): {"gold": {"table_0": {"SJC 1L": 119_000, "Nhẫn 9999": 114_500}}},
        d(1): {"gold": {"table_0": {"SJC 1L": 120_000, "Nhẫn 9999": 115_000}}},
        d(0): {"gold": {}}}),  # the last run of today failed to parse the table
    ("currency-rate-emailer", "rate_history.csv"):
        "timestamp,currency,rate\n"
        f"{d(1)} 08:00,USD,26000\n{d(1)} 08:00,EUR,30000\n{d(0)} 09:00,USD,26260\n{d(0)} 09:00,EUR,29700\n",
    ("vn-stock-price-emailer", "price_history.csv"):
        f"timestamp,ticker,close\n{d(1)} 15:00,VIC,100\n{d(0)} 15:00,VIC,110\n{d(0)} 15:00,FPT,90\n",
    ("fuel-price-emailer", "history.csv"):
        "timestamp,product,price,price_zone2\n"
        f"{d(12)} 15:10,Xăng E10 RON 95-III,18000,18360\n{d(12)} 15:10,Dầu cũ,15000,15300\n"
        f"{d(5)} 15:10,Xăng E10 RON 95-III,18900,19270\n{d(5)} 15:10,\"DO 0,05S-II\",22180,22620\n",
    ("air-quality-emailer", "aqi_history.csv"):
        f"date,city,aqi\n{d(1)},Hà Nội,95\n{d(1)},TP.HCM,60\n{d(0)},Hà Nội,168\n{d(0)},TP.HCM,72\n",
    ("interest-rate-emailer", "last_rates.json"): json.dumps({
        "central_banks": {"SBV": {"policy": "4.50%"}},
        "commercial_banks": {"A": [{"term": "12 tháng", "online": "5,9", "counter": "5,5"}],
                             "B": [{"term": "12M", "online": "6.3%", "counter": "6"}]}}),
    ("tech-price-mailer", "docs/price_history_latest.csv"):
        "Retailer,Category,Item,Price (VND),7 ngày change,Product URL\n"
        "X,SSD,SSD 1TB,1.990.000,-12%,https://x.vn/ssd\nX,RAM,RAM 16GB,990.000,+5%,https://x.vn/ram\nX,RAM,RAM 8GB,500.000,,\n",
    ("phone-tablet-price-emailer", "docs/models.json"): json.dumps({"updated_at": "2026-10-07T01:00:00+00:00", "models": [
        {"key": "a", "model": "Apple iPhone 16 128GB", "category": "phone",
         "offers": [{"shop": "t", "shop_name": "Tiki", "price": 19_000_000, "url": "https://tiki.vn/x"},
                    {"shop": "c", "shop_name": "CellphoneS", "price": 19_500_000}],
         "history": [[d(10), 20_000_000, "t"], [d(0), 19_000_000, "t"]]},
        {"key": "b", "model": "Only One Shop 64GB", "category": "phone",
         "offers": [{"shop": "t", "shop_name": "Tiki", "price": 3_000_000}], "history": []}]}),
}

NOW = datetime.now(timezone.utc)
ago = lambda hours: (NOW - timedelta(hours=hours)).isoformat(timespec="seconds")  # noqa: E731
FILES.update({
    ("ca-dao", "docs/digest.json"): json.dumps({
        "generated_at": ago(1), "link": ["Tra cứu thêm", "https://x/ca-dao/"],
        "blocks": [{"type": "lines", "size": "large", "lines": ["Công cha như núi Thái Sơn\nNghĩa mẹ như nước"]}],
        "text": ["Công cha như núi Thái Sơn"]}),
    ("nong-lich-emailer", "docs/digest.json"): json.dumps({"generated_at": ago(30), "blocks": [], "text": []}),
    ("law-news-emailer", "docs/digest.json"): json.dumps({"generated_at": ago(24 * 6), "blocks": []}),
    ("9gag-meme-emailer", "docs/digest.json"): json.dumps({"generated_at": ago(5), "items": [
        {"id": "a", "title": "Old meme", "url": "https://9gag.com/a", "image": "https://i/a.jpg", "seen_at": ago(40)},
        {"id": "b", "title": "Meme 1", "url": "https://9gag.com/b", "image": "https://i/b.jpg", "meta": "900 upvotes", "seen_at": ago(5)},
        {"id": "c", "title": "Meme 2", "url": "https://9gag.com/c", "image": "https://i/c.jpg", "seen_at": ago(5)}]}),
    ("house-price-emailer", "docs/digest.json"): json.dumps({"generated_at": ago(2), "items": [
        {"id": str(n), "title": f"Nhà {n}", "url": f"https://m/{n}", "meta": "Cầu Giấy · 50 m² · 5 tỷ", "seen_at": ago(n)}
        for n in range(1, 5)]}),
})


def fake_fetch(repo, path, ref="main", owner=None):
    return FILES.get((repo, path))


def _run(name, path, conclusion, at="2026-10-09T01:00:00Z"):
    return {"name": name, "path": f".github/workflows/{path}", "status": "completed", "conclusion": conclusion,
            "created_at": at, "html_url": f"https://github.com/o/r/actions/runs/{abs(hash((name, at)))}"}


RUNS = {
    "currency-rate-emailer": [_run("Send Currency Rate Summary", "send-currency-rate.yml", "failure", "2026-10-09T07:09:07Z"),
                              _run("Send Currency Rate Summary", "send-currency-rate.yml", "failure")],
    "phone-tablet-price-emailer": [_run("Deploy Pages", "pages.yml", "failure"),
                                   _run("Send phone & tablet prices", "send-phone-prices.yml", "success")],
    "gold-price-emailer": [],  # Actions not enabled: never runs
}


with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as _f:
    WORKFLOWS = {r["name"]: r["workflow"] for r in json.load(_f)["repos"]}


def fake_runs(repo, since, owner=None):
    if repo == "broken-repo":
        raise RuntimeError("HTTP 403")
    return RUNS.get(repo, [_run("Main", WORKFLOWS[repo], "success")])


def no_streak(owner, repo):
    return []


class Sources(unittest.TestCase):
    def setUp(self):
        self._orig = summary_sources.fetch_file, summary_sources.failure_streak
        summary_sources.fetch_file = fake_fetch
        summary_sources.failure_streak = no_streak

    def tearDown(self):
        summary_sources.fetch_file, summary_sources.failure_streak = self._orig

    def run_source(self, name, **opt):
        return summary_core.SOURCES[name]["fn"](opt)

    def test_every_block_is_well_formed(self):
        for name in daily_summary.DEFAULT_SOURCES:
            s = self.run_source(name)
            self.assertTrue(s["ok"], name)
            for b in s["blocks"]:
                self.assertIn(b["type"], ("chart", "tiles", "table"), name)
                if b["type"] == "table":
                    for r in b["rows"]:
                        self.assertEqual(len(r), len(b["columns"]), name)

    def test_values(self):
        gold = self.run_source("gold")
        self.assertEqual(gold["blocks"][1]["rows"][0], ["SJC 1L", 120_000_000, 0.84])
        cur = self.run_source("currency")["blocks"][0]["items"]
        self.assertEqual([(i["label"], i["change_pct"]) for i in cur], [("USD", 1.0), ("EUR", -1.0)])
        self.assertEqual(self.run_source("interest")["blocks"][1]["rows"], [["SBV", "4,50%"]])
        rates = self.run_source("interest")["blocks"][0]["rows"]
        self.assertEqual([r[0] for r in rates], ["B", "A"])  # highest online rate first
        tech = self.run_source("tech")["blocks"]
        self.assertEqual(tech[0]["rows"][0][0], ["SSD 1TB", "https://x.vn/ssd"])
        phones = self.run_source("phones")["blocks"][0]["rows"]
        self.assertEqual(len(phones), 1)  # models in one shop only are left out
        self.assertEqual(phones[0][1:], [19_000_000, "Tiki", 2, -5.0])

    def test_fuel_prices_hold_until_the_next_table(self):
        s = self.run_source("fuel")
        block = s["blocks"][0]
        # "Dầu cũ" left the price table, so it is not shown at its old price.
        self.assertEqual([(i["label"], i["value"], i["change_pct"]) for i in block["items"]],
                         [("Xăng E10 RON 95-III", 18900, 5.0), ("DO 0,05S-II", 22180, None)])
        self.assertEqual(block["items"][1]["note"], "kỳ đầu")
        chart = daily_summary.section_chart({"id": "fuel", "blocks": s["blocks"]})
        self.assertIn(f"Xăng E10 RON 95-III: 18.900 đ, ▲ +5,0% so với {d(12)[8:]}/{d(12)[5:7]}", chart["text"][0])
        self.assertEqual(len(chart["text"]), 2)

    def test_air_quality_shows_the_level_and_no_change(self):
        s = self.run_source("air")
        self.assertEqual([(i["label"], i["value"], i["note"]) for i in s["blocks"][0]["items"]],
                         [("Hà Nội", 168, "Xấu"), ("TP.HCM", 72, "Trung bình")])
        chart = daily_summary.section_chart({"id": "air", "blocks": s["blocks"]})
        self.assertIn("Hà Nội: 168, từ ", chart["text"][0])
        self.assertNotIn("%", chart["text"][0])

    def test_brands_at_the_same_price_get_one_line(self):
        days = [(d(n), 135_000_000 + n * 100_000) for n in range(9, -1, -1)]
        near = [(day, v + 200_000) for day, v in days]
        far = [(day, v * 1.1) for day, v in days]
        block = summary_core.chart([{"name": n, "points": p} for n, p in
                                    (("SJC", days), ("PNJ", days), ("DOJI", near), ("Nhẫn", far))], "VND")
        chart = daily_summary.section_chart({"id": "gold", "blocks": [block]})
        self.assertEqual([line.split(":")[0] for line in chart["text"]], ["- SJC", "- Nhẫn"])
        self.assertIn("PNJ, DOJI gần như trùng với SJC.", chart["html"])

    def test_a_fall_is_green_only_for_things_to_buy(self):
        self.assertIn("#1A7F4B", daily_summary.fmt_change(-5.0, good="down"))
        self.assertIn("#C6362B", daily_summary.fmt_change(-5.0))
        self.assertIn("-5,00%", daily_summary.fmt_change(-5.0))
        for name in ("tech", "phones", "fuel"):
            self.assertTrue(all(b.get("good") == "down" for b in self.run_source(name)["blocks"]), name)

    def test_missing_data_is_not_an_error(self):
        summary_sources.fetch_file = lambda *a, **k: None
        for name in daily_summary.DEFAULT_SOURCES:
            self.assertFalse(self.run_source(name)["ok"], name)

    def test_health_lists_failing_bots_first(self):
        orig = summary_sources.fetch_runs
        summary_sources.fetch_runs = fake_runs
        try:
            s = self.run_source("health")
        finally:
            summary_sources.fetch_runs = orig
        rows = s["blocks"][0]["rows"]
        names = [r[0][0] for r in rows]
        # failures first (in config order), then bots that never ran, then healthy ones
        self.assertEqual(names[:3], ["phone-tablet-price-emailer", "currency-rate-emailer", "gold-price-emailer"])
        cur = rows[names.index("currency-rate-emailer")]
        self.assertEqual(cur[1:3], [2, 2])
        self.assertIn("14:09 09/10", cur[3])  # 07:09 UTC in Vietnam time
        self.assertTrue(cur[0][1].startswith("https://github.com/"))
        self.assertIn("Deploy Pages", rows[names.index("phone-tablet-price-emailer")][3])  # side workflows count too
        self.assertIn("không chạy", rows[names.index("gold-price-emailer")][3])
        self.assertTrue(all("bình thường" in r[3] for r in rows[3:]))
        self.assertTrue(s["note"].startswith("3 bot"))

    def test_health_gives_a_weekly_bot_a_week_before_it_counts_as_not_running(self):
        now = datetime.now(timezone.utc)
        iso = lambda d: (now - d).strftime("%Y-%m-%dT%H:%M:%SZ")
        law = "law-news-emailer"
        self.assertEqual(json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["repos"][-1]["every_days"], 7)

        def runs_since(law_runs):
            def fetch(repo, since, owner=None):
                if repo != law:
                    return fake_runs(repo, since)
                stamp = since.strftime("%Y-%m-%dT%H:%M:%SZ")
                return [r for r in law_runs if r["created_at"] >= stamp]
            return fetch

        orig = summary_sources.fetch_runs
        try:
            # Ran three days ago (Monday), nothing since: fine, and not counted in the 24 hours.
            summary_sources.fetch_runs = runs_since([
                _run("Tests", "tests.yml", "success", iso(timedelta(hours=2))),
                _run("Weekly law bulletin", WORKFLOWS[law], "success", iso(timedelta(days=3)))])
            rows = self.run_source("health")["blocks"][0]["rows"]
            row = next(r for r in rows if r[0][0] == law)
            self.assertEqual(row[1:3], [1, 0])
            self.assertIn("bình thường (chạy mỗi tuần, lần gần nhất", row[3])
            # Last ran nine days ago: a missed week.
            summary_sources.fetch_runs = runs_since([
                _run("Weekly law bulletin", WORKFLOWS[law], "success", iso(timedelta(days=9)))])
            rows = self.run_source("health")["blocks"][0]["rows"]
            row = next(r for r in rows if r[0][0] == law)
            self.assertIn("không chạy", row[3])
        finally:
            summary_sources.fetch_runs = orig

    def test_health_flags_a_bot_that_ran_but_did_not_send(self):
        orig = summary_sources.fetch_runs, summary_sources.fetch_file
        blocked = json.dumps({"status": "blocked by Reddit - API credentials needed"})
        summary_sources.fetch_runs = fake_runs
        summary_sources.fetch_file = lambda repo, path, ref="main", owner=None: (
            blocked if (repo, path) == ("reddit-top-post-emailer", "docs/latest.json") else fake_fetch(repo, path, ref, owner))
        try:
            s = self.run_source("health")
        finally:
            summary_sources.fetch_runs, summary_sources.fetch_file = orig
        rows = s["blocks"][0]["rows"]
        names = [r[0][0] for r in rows]
        reddit = rows[names.index("reddit-top-post-emailer")]
        self.assertIn("bị Reddit chặn", reddit[3])
        self.assertEqual(names.index("reddit-top-post-emailer"), 3)  # after failures and never-run bots, before healthy ones
        self.assertTrue(s["note"].startswith("4 bot"))

    def test_health_puts_a_failure_streak_first_and_in_the_subject(self):
        def streak(owner, repo):
            if repo["name"] != "air-quality-emailer":
                return []
            return [(_run("Send", "x.yml", "success", "2026-12-23T03:19:03Z"), "Không đọc được AQI của Hà Nội."),
                    (_run("Send", "x.yml", "failure", "2026-12-22T03:19:03Z"), None)]
        orig = summary_sources.fetch_runs
        summary_sources.fetch_runs, summary_sources.failure_streak = fake_runs, streak
        try:
            s = self.run_source("health")
        finally:
            summary_sources.fetch_runs = orig
        first = s["blocks"][0]["rows"][0]
        self.assertEqual(first[0][0], "air-quality-emailer")
        self.assertIn("lỗi 2 lần liền, lần gần nhất 10:19 23/12: Không đọc được AQI", first[3])
        self.assertEqual(s["alert"], "1 bot lỗi 2 lần liền trở lên")
        self.assertTrue(s["note"].startswith("1 bot lỗi 2 lần liền trở lên · 4 bot cần xem lại"))
        subject, _, _, _ = daily_summary.build_email({"sections": [{"id": "health", "title": "Bot", **s}]})
        self.assertTrue(subject.endswith(" - 1 bot lỗi 2 lần liền trở lên"))

    def test_one_failed_run_is_not_a_streak(self):
        orig = summary_sources.fetch_runs
        summary_sources.fetch_runs = fake_runs
        summary_sources.failure_streak = lambda owner, repo: (
            [(_run("Send", "x.yml", "failure"), None)] if repo["name"] == "air-quality-emailer" else [])
        try:
            s = self.run_source("health")
        finally:
            summary_sources.fetch_runs = orig
        self.assertIsNone(s["alert"])
        self.assertNotIn("lần liền", " ".join(r[3] for r in s["blocks"][0]["rows"]))

    def test_health_survives_an_unreadable_streak(self):
        def broken(owner, repo):
            raise RuntimeError("HTTP 502")
        orig = summary_sources.fetch_runs
        summary_sources.fetch_runs, summary_sources.failure_streak = fake_runs, broken
        try:
            s = self.run_source("health")
        finally:
            summary_sources.fetch_runs = orig
        self.assertTrue(s["ok"])
        self.assertIsNone(s["alert"])

    def test_health_survives_an_unreadable_repo(self):
        orig = summary_sources.fetch_runs
        summary_sources.fetch_runs = lambda repo, since, owner=None: fake_runs("broken-repo", since)
        try:
            s = self.run_source("health")
        finally:
            summary_sources.fetch_runs = orig
        self.assertFalse(s["ok"])  # nothing readable at all
        self.assertIn("không đọc được", s["blocks"][0]["rows"][0][3])

    def test_digest_lines_and_link(self):
        s = self.run_source("digest", repo="ca-dao")
        self.assertTrue(s["ok"] and s["digest"])
        self.assertEqual(s["blocks"][0]["type"], "lines")
        self.assertEqual(s["link"], ["Tra cứu thêm", "https://x/ca-dao/"])

    def test_digest_too_old_is_not_today_news(self):
        s = self.run_source("digest", repo="nong-lich-emailer")
        self.assertFalse(s["ok"])
        self.assertFalse(s["hidden"])
        self.assertIn("chưa có bản mới", s["reason"])
        law = self.run_source("digest", repo="law-news-emailer", max_age_hours=30, hide_when_old=True)
        self.assertTrue(law["hidden"])
        self.assertTrue(self.run_source("digest", repo="missing", hide_when_old=True)["hidden"])

    def test_digest_private_repo_needs_the_token(self):
        with mock.patch.object(summary_core, "TOKEN", ""):
            s = self.run_source("digest", repo="ca-dao", private=True)
        self.assertTrue(s["hidden"])
        self.assertFalse(s["ok"])
        with mock.patch.object(summary_core, "TOKEN", "t"):
            self.assertTrue(self.run_source("digest", repo="ca-dao", private=True)["ok"])

    def test_digest_items_since_the_last_email_newest_first(self):
        with mock.patch.object(summary_sources, "items_since", return_value=NOW - timedelta(hours=24)):
            memes = self.run_source("digest", repo="9gag-meme-emailer", max_age_hours=0, layout="cards")
            house = self.run_source("digest", repo="house-price-emailer", max_age_hours=0, limit=2)
        cards = memes["blocks"][0]
        self.assertEqual(cards["type"], "cards")
        self.assertEqual([i["title"] for i in cards["items"]], ["Meme 1", "Meme 2"])  # the 40-hour-old one is out
        self.assertEqual(house["blocks"][0]["type"], "links")
        self.assertEqual([i["title"] for i in house["blocks"][0]["items"]], ["Nhà 1", "Nhà 2"])
        self.assertEqual(house["note"], "và 2 tin khác")

    def test_items_since_uses_the_last_morning_email(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sent.json")
            with open(path, "w") as f:
                json.dump({"date": "x", "at": (NOW - timedelta(hours=20)).isoformat()}, f)
            self.assertEqual(round((NOW - summary_sources.items_since(NOW, 24, path)).total_seconds() / 3600), 20)
            with open(path, "w") as f:
                json.dump({"at": (NOW - timedelta(days=5)).isoformat()}, f)
            self.assertEqual(round((NOW - summary_sources.items_since(NOW, 24, path)).total_seconds() / 3600), 24)
            self.assertEqual(round((NOW - summary_sources.items_since(NOW, 24, path + "x")).total_seconds() / 3600), 24)

    def test_csv_history_needs_no_code(self):
        s = self.run_source("csv_history", repo="vn-stock-price-emailer", path="price_history.csv",
                            key_col="ticker", value_col="close", keys=["FPT"])
        self.assertEqual([i["label"] for i in s["blocks"][0]["items"]], ["FPT"])

    def test_price_adjustment_is_not_a_mover(self):
        # HDB's bonus shares: the bot stored 28000 then 28000/1.3 overnight, a -20%
        # "move" that no exchange allows in a day (UPCoM, the widest band, is ±15%).
        stocks = ("timestamp,ticker,close\n"
                  f"{d(1)} 09:00,HDB,27950\n{d(1)} 09:00,VIC,100\n{d(1)} 09:00,FPT,90\n"
                  f"{d(1)} 15:06,HDB,28000\n{d(0)} 07:53,HDB,21538.46156\n"
                  f"{d(0)} 15:00,HDB,22400\n{d(0)} 15:00,VIC,105\n{d(0)} 15:00,FPT,99\n")
        summary_sources.fetch_file = lambda repo, path, **k: stocks
        s = self.run_source("stocks")
        movers = s["blocks"][1]["rows"]
        self.assertEqual([m[0] for m in movers], ["FPT", "VIC"])
        hdb = s["blocks"][0]["items"][0]
        self.assertEqual((hdb["label"], hdb["change_pct"], hdb["note"]), ("HDB", None, "điều chỉnh giá"))
        self.assertIn("HDB", s["note"])
        self.assertEqual(s["text"][0], "HDB: 22.400 (điều chỉnh giá)")
        _, html, text, _ = daily_summary.build_email({"sections": [{"id": "stocks", "title": "Chứng khoán", **s}]})
        self.assertNotIn("-19,", html + text)
        self.assertNotIn("-19.", html + text)
        self.assertIn("điều chỉnh giá", html)

    def test_tickers_the_bot_stopped_tracking_are_left_out(self):
        # vn-stock-price-emailer tracks the top 250 stocks; one that drops out keeps
        # its old rows at the top of price_history.csv. They were shown as today's
        # tiles (one point, month-old price) and set the section's as_of.
        stocks = ("timestamp,ticker,close\n"
                  f"{d(40)} 09:56,KOS,7220\n{d(30)} 15:05,PLC,21400\n"
                  f"{d(1)} 15:00,VIC,100\n{d(1)} 15:00,FPT,90\n"
                  f"{d(0)} 15:00,VIC,105\n{d(0)} 15:00,FPT,99\n")
        summary_sources.fetch_file = lambda repo, path, **k: stocks
        s = self.run_source("stocks")
        self.assertEqual([i["label"] for i in s["blocks"][0]["items"]], ["VIC", "FPT"])
        self.assertEqual(s["as_of"], f"{d(0)} 15:00")
        self.assertEqual([m[0] for m in s["blocks"][1]["rows"]], ["FPT", "VIC"])
        # A ticker named in config.json is still shown, just with no change.
        s = self.run_source("stocks", keys=["KOS", "VIC"])
        self.assertEqual([(i["label"], i["change_pct"]) for i in s["blocks"][0]["items"]],
                         [("KOS", None), ("VIC", 5.0)])

    def test_a_change_across_a_long_gap_is_not_a_24h_move(self):
        # PHS had rows 11 days apart; its -14% over those days was listed as the
        # biggest "24 giờ" move.
        stocks = ("timestamp,ticker,close\n"
                  f"{d(11)} 15:00,PHS,11300\n{d(3)} 15:00,VIC,100\n"
                  f"{d(0)} 15:00,PHS,9700\n{d(0)} 15:00,VIC,102\n")
        summary_sources.fetch_file = lambda repo, path, **k: stocks
        s = self.run_source("stocks")
        items = {i["label"]: i["change_pct"] for i in s["blocks"][0]["items"]}
        self.assertEqual(items, {"PHS": None, "VIC": 2.0})  # 3 days back (a weekend) still counts
        self.assertEqual([m[0] for m in s["blocks"][1]["rows"]], ["VIC"])
        self.assertNotIn("note", s)  # nor is it taken for a price adjustment

    def test_pct_change_max_age(self):
        from datetime import datetime
        t = datetime(2026, 12, 18, 15, 0)
        pts = [(t - timedelta(days=11), 113.0), (t, 97.0)]
        self.assertEqual(summary_core.pct_change(pts), -14.16)
        self.assertIsNone(summary_core.pct_change(pts, max_age_hours=96))

    def test_text_shows_a_dash_when_there_is_no_change_yet(self):
        summary_sources.fetch_file = lambda repo, path, **k: "timestamp,currency,rate\n" f"{d(0)} 09:00,USD,25641.03\n"
        s = self.run_source("currency")
        self.assertEqual(s["text"], ["USD: 25.641,03 (—)"])
        _, _, text, _ = daily_summary.build_email({"sections": [{"id": "currency", "title": "Tỷ giá", **s}]})
        self.assertNotIn("None", text)
        summary_sources.fetch_file = fake_fetch
        self.assertEqual(self.run_source("currency")["text"][0], "USD: 26.260 (+1%)")


class ConfigAndEmail(unittest.TestCase):
    def test_config_entries(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"summary_sources": ["gold", "nope",
                                           {"source": "csv_history", "id": "fx2", "title": "Tỷ giá 2", "repo": "r"}]}, f)
        try:
            entries = daily_summary.load_source_config(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual([(e["id"], e["source"]) for e in entries], [("gold", "gold"), ("fx2", "csv_history")])
        self.assertEqual(entries[1]["title"], "Tỷ giá 2")
        self.assertEqual(entries[1]["options"], {"repo": "r"})

    def test_repo_config_is_valid(self):
        entries = daily_summary.load_source_config(os.path.join(ROOT, "config.json"))
        ids = [e["id"] for e in entries]
        self.assertEqual([i for i in ids if i in daily_summary.DEFAULT_SOURCES + ["health"]],
                         ["health"] + daily_summary.DEFAULT_SOURCES)
        self.assertEqual({e["source"] for e in entries if e["id"] not in daily_summary.DEFAULT_SOURCES + ["health"]},
                         {"digest"})

    def test_email_renders_every_block(self):
        orig = summary_sources.fetch_file, summary_sources.fetch_runs, summary_sources.failure_streak
        summary_sources.fetch_file, summary_sources.fetch_runs, summary_sources.failure_streak = fake_fetch, fake_runs, no_streak
        try:
            # The repo's real data/summary_sent.json says when today's email went out,
            # which would drop the fixtures' items depending on the time of day.
            with mock.patch.object(summary_sources, "items_since", return_value=NOW - timedelta(hours=24)):
                sections = [daily_summary.run_source({**e, "fn": summary_core.SOURCES[e["source"]]["fn"]})
                            for e in daily_summary.load_source_config(os.path.join(ROOT, "config.json"))]
        finally:
            summary_sources.fetch_file, summary_sources.fetch_runs, summary_sources.failure_streak = orig
        sections.append({"id": "x", "title": "Broken", "ok": False, "reason": "lỗi: boom"})
        subject, html, text, _ = daily_summary.build_email({"sections": sections})
        self.assertIn("Tổng hợp buổi sáng", subject)
        for needle in ("Tình trạng các bot", "currency-rate-emailer", "Giá vàng", "120.000.000", "USD", "https://x.vn/ssd", "Apple iPhone 16 128GB", "lỗi: boom",
                       "Công cha như núi Thái Sơn<br>Nghĩa mẹ", "https://x/ca-dao/", "Nhà 1", "https://i/b.jpg"):
            self.assertIn(needle, html)
        self.assertIn("GIÁ VÀNG", text)
        self.assertNotIn("Luật mới trong tuần", html)  # a weekly bot's old section is left out
        self.assertIn("Nông lịch hôm nay", html)  # a daily one that is late says so

    def test_email_draws_the_history_as_inline_images(self):
        points = [["2026-12-01", 100], ["2026-12-02", 110]]
        sections = [
            {"id": "gold", "title": "Giá vàng", "ok": True,
             "blocks": [summary_core.chart([{"name": "SJC", "points": points}], "VND")]},
            {"id": "stocks", "title": "Chứng khoán", "ok": True,
             "blocks": [summary_core.tiles([{"label": "VIC", "value": 1, "change_pct": None, "points": points[:1]}], "VND")]},
            {"id": "tech", "title": "Linh kiện", "ok": True, "blocks": []},
        ]
        _, html, text, images = daily_summary.build_email({"sections": sections})
        self.assertEqual([i[0] for i in images], ["chart-gold"])  # one point is no chart
        self.assertTrue(images[0][1].startswith(b"\x89PNG"))
        self.assertIn('src="cid:chart-gold"', html)
        self.assertNotIn("chart-stocks", html)
        self.assertIn("SJC: 110 đ, ▲ +10,0% so với 01/12", text)


class MorningSend(unittest.TestCase):
    """The first scheduled run from 7:00 sends; the rest of the day skip."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self._orig = daily_summary.SENT_FILE
        daily_summary.SENT_FILE = os.path.join(self.dir.name, "data", "summary_sent.json")

    def tearDown(self):
        daily_summary.SENT_FILE = self._orig
        self.dir.cleanup()

    def at(self, day, hour, minute=0):
        return datetime(2026, 12, day, hour, minute, tzinfo=daily_summary.TZ)

    def test_not_before_seven(self):
        self.assertFalse(daily_summary.due_today(self.at(24, 6, 59)))
        self.assertTrue(daily_summary.due_today(self.at(24, 7, 0)))

    def test_once_a_day_however_late(self):
        self.assertTrue(daily_summary.due_today(self.at(24, 13, 42)))  # the scheduler ran 6 hours late
        daily_summary.mark_sent(self.at(24, 13, 42))
        self.assertFalse(daily_summary.due_today(self.at(24, 16, 0)))
        self.assertFalse(daily_summary.due_today(self.at(24, 23, 59)))
        self.assertFalse(daily_summary.due_today(self.at(25, 6, 0)))
        self.assertTrue(daily_summary.due_today(self.at(25, 7, 30)))

    def test_send_if_due_skips_without_touching_gmail(self):
        daily_summary.mark_sent()
        daily_summary.cmd_send(if_due=True)  # would fail on the missing Gmail settings if it tried

    def test_the_seeded_file_marks_the_day_already_sent(self):
        sent = json.load(open(os.path.join(ROOT, "data", "summary_sent.json"), encoding="utf-8"))
        self.assertRegex(sent["date"], r"^\d{4}-\d{2}-\d{2}$")


class FetchFileTest(unittest.TestCase):
    """fetch_file tries again when GitHub answers a 5xx, and 404 means no file."""

    class Resp:
        def __init__(self, status, text=""):
            self.status_code, self.text, self.headers = status, text, {}

        def raise_for_status(self):
            if self.status_code >= 400:
                import requests
                raise requests.HTTPError(f"{self.status_code}", response=self)

    def run_with(self, answers):
        import requests
        calls = []

        def fake_get(url, **kwargs):
            calls.append(url)
            return answers[len(calls) - 1]
        orig = requests.get, summary_core.FETCH_WAIT, summary_core.TOKEN
        requests.get, summary_core.FETCH_WAIT, summary_core.TOKEN = fake_get, 0, ""
        try:
            return summary_core.fetch_file("fuel-price-emailer", "history.csv"), calls
        finally:
            requests.get, summary_core.FETCH_WAIT, summary_core.TOKEN = orig

    def test_retries_a_503(self):
        text, calls = self.run_with([self.Resp(503), self.Resp(200, "a,b")])
        self.assertEqual(text, "a,b")
        self.assertEqual(len(calls), 2)

    def test_404_is_no_file(self):
        text, calls = self.run_with([self.Resp(404)])
        self.assertIsNone(text)
        self.assertEqual(len(calls), 1)

    def test_gives_up_after_three_tries(self):
        import requests
        with self.assertRaises(requests.HTTPError):
            self.run_with([self.Resp(503)] * 3)


if __name__ == "__main__":
    unittest.main()
