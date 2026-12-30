"""Offline tests for flight-price/flight_price_emailer.py (no network, no token)."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "flight-price"))

import flight_price_emailer as fp  # noqa: E402

TODAY = date(2026, 12, 30)


def sample():
    with open(os.path.join(HERE, "fixtures", "flight_grouped_prices_sample.json"), encoding="utf-8") as f:
        return json.load(f)


class FakeResp:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class ParseTest(unittest.TestCase):
    def test_months_kinds_and_links(self):
        fares = fp.parse_grouped(sample(), TODAY)
        # December's fare departed before today; 2028 is past 12 months; "abc" is no price.
        self.assertEqual(sorted(fares), ["2027-01", "2027-02"])
        jan, feb = fares["2027-01"], fares["2027-02"]
        self.assertEqual(jan["price"], 2150000)
        self.assertEqual(jan["kind"], "mot-chieu")
        self.assertEqual(feb["kind"], "khu-hoi")
        self.assertEqual(feb["return"], "2027-02-10")
        self.assertEqual(jan["link"], "https://www.aviasales.com/search/HAN1201BKK1?t=x")

    def test_failed_answer_raises(self):
        with self.assertRaises(ValueError):
            fp.parse_grouped({"success": False, "error": "bad"}, TODAY)

    def test_month_keys(self):
        keys = fp.month_keys(TODAY)
        self.assertEqual(len(keys), 12)
        self.assertEqual(keys[0], "2026-12")
        self.assertEqual(keys[-1], "2027-11")


class HistoryTest(unittest.TestCase):
    def rows(self):
        base = {"kind": "mot-chieu", "airline": "VJ", "transfers": 0, "depart": "2027-01-12", "return": ""}
        return [
            {"date": "2026-12-20", "dest": "BKK", "month": "2027-01", "price": 2600000, **base},
            {"date": "2026-12-23", "dest": "BKK", "month": "2027-01", "price": 2500000, **base},
            {"date": "2026-12-29", "dest": "BKK", "month": "2027-01", "price": 2400000, **base},
        ]

    def test_reference_is_a_week_old(self):
        ref = fp.reference(self.rows(), "BKK", "2027-01", "mot-chieu", TODAY)
        self.assertEqual(ref["date"], "2026-12-23")

    def test_reference_falls_back_to_oldest(self):
        ref = fp.reference(self.rows()[2:], "BKK", "2027-01", "mot-chieu", TODAY)
        self.assertEqual(ref["date"], "2026-12-29")
        self.assertIsNone(fp.reference(self.rows(), "BKK", "2027-01", "khu-hoi", TODAY))

    def test_merge_replaces_today_and_drops_old(self):
        old = self.rows() + [{"date": "2025-01-01", "dest": "BKK", "month": "2025-02", "price": 1, "kind": "mot-chieu"},
                             {"date": "2026-12-30", "dest": "BKK", "month": "2027-01", "price": 9, "kind": "mot-chieu"}]
        merged = fp.merge_today(old, TODAY, {"BKK": fp.parse_grouped(sample(), TODAY)})
        today = [r for r in merged if r["date"] == "2026-12-30"]
        self.assertEqual(sorted(r["month"] for r in today), ["2027-01", "2027-02"])
        self.assertFalse(any(r["date"] == "2025-01-01" for r in merged))

    def test_history_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "h.csv")
            fp.write_history(self.rows(), path)
            back = fp.read_history(path)
        self.assertEqual([r["price"] for r in back], [2600000, 2500000, 2400000])


class DigestTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.paths = {
            "HISTORY_FILE": os.path.join(d, "data", "history.csv"),
            "PRICES_FILE": os.path.join(d, "prices.json"),
            "CHART_FILE": os.path.join(d, "chart.json"),
            "DIGEST_FILE": os.path.join(d, "digest.json"),
            "DAILY_FILE": os.path.join(d, "state", "daily_done.json"),
        }
        self.patches = [mock.patch.object(fp, k, v) for k, v in self.paths.items()]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.dir.cleanup()

    def read(self, key):
        with open(self.paths[key], encoding="utf-8") as f:
            return json.load(f)

    def test_without_token_saves_a_line(self):
        with mock.patch.dict(os.environ, {"TRAVELPAYOUTS_TOKEN": ""}):
            fp.run_digest(today=TODAY, now=datetime(2026, 12, 29, 22, 5, tzinfo=timezone.utc))
        self.assertIn("TRAVELPAYOUTS_TOKEN", self.read("DIGEST_FILE")["text"][0])
        self.assertFalse(os.path.exists(self.paths["PRICES_FILE"]))

    def test_full_run_and_drop(self):
        fp.write_history([{"date": "2026-12-22", "dest": "BKK", "month": "2027-01", "price": 2600000,
                           "kind": "mot-chieu", "airline": "VJ", "transfers": 0, "depart": "2027-01-10", "return": ""}],
                         self.paths["HISTORY_FILE"])
        calls = []

        def get(url, **kw):
            calls.append(kw["params"]["destination"])
            if kw["params"]["destination"] != "BKK":
                return FakeResp({"success": True, "currency": "vnd", "data": {}})
            return FakeResp(sample())

        with mock.patch.dict(os.environ, {"TRAVELPAYOUTS_TOKEN": "t", "MAX_CALLS": "12"}):
            fp.run_digest(today=TODAY, now=datetime(2026, 12, 29, 22, 5, tzinfo=timezone.utc), get=get)
        self.assertEqual(len(calls), 12)  # MAX_CALLS caps the requests
        prices = self.read("PRICES_FILE")
        bkk = next(d for d in prices["destinations"] if d["code"] == "BKK")
        jan = bkk["months"]["2027-01"]
        self.assertEqual((jan["week_ago"], jan["lowest"]), (2600000, 2150000))
        far = next(d for d in prices["destinations"] if d["code"] == "FRA")
        self.assertIn("giới hạn", far["error"])
        digest = self.read("DIGEST_FILE")
        table = digest["blocks"][0]
        self.assertEqual(table["rows"][0][3], -17.3)
        self.assertIn("Bangkok", table["rows"][0][0][0])
        self.assertEqual(self.read("CHART_FILE")["panels"][0]["title"], "Hà Nội → Bangkok")

    def test_refused_token_stops_all_requests(self):
        import requests
        calls = []

        def get(url, **kw):
            calls.append(1)
            r = requests.Response()
            r.status_code = 401
            raise requests.exceptions.HTTPError(response=r)

        with mock.patch.dict(os.environ, {"TRAVELPAYOUTS_TOKEN": "t"}):
            fp.run_digest(today=TODAY, now=datetime(2026, 12, 29, 22, 5, tzinfo=timezone.utc), get=get)
        self.assertEqual(len(calls), 1)
        self.assertTrue(any("từ chối" in t for t in self.read("DIGEST_FILE")["text"]))

    def test_other_currency_is_refused(self):
        with self.assertRaises(ValueError):
            fp.fetch_route("HAN", "BKK", "t", TODAY, get=lambda url, **kw: FakeResp({**sample(), "currency": "rub"}))


class DataFilesTest(unittest.TestCase):
    def test_destinations(self):
        origin, dests = fp.load_destinations()
        self.assertEqual(origin, "HAN")
        codes = [d["code"] for d in dests]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertTrue(any(d["group"] == "vn" for d in dests) and any(d["group"] == "intl" for d in dests))
        for d in dests:
            self.assertRegex(d["code"], r"^[A-Z]{3}$")
            self.assertTrue(all(1 <= m <= 12 for m in d["mua_bao"] + d["dong_khach"]))


if __name__ == "__main__":
    unittest.main()
