#!/usr/bin/env python3
"""Build khi-hau.json: average weather of each month for every destination.

Run by hand, rarely (the averages hardly change): one request per destination
to Open-Meteo's historical weather API (free for non-commercial use, data
CC BY 4.0, https://open-meteo.com/), over the 10 full years START..END, with a
pause between requests so the server is not hammered.

    python tools/build_climate.py            # all destinations
    python tools/build_climate.py DAD BKK    # only these (others kept)

Per month: mean daily high and low (°C), rain (mm in the month), days with at
least 1 mm of rain, and sunshine (hours a day).
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://archive-api.open-meteo.com/v1/archive"
START, END = "2016-01-01", "2025-12-31"
OUT = os.path.join(ROOT, "khi-hau.json")


def monthly(daily):
    """Open-Meteo daily arrays -> 12 month averages."""
    acc = {m: {"hi": [], "lo": [], "rain": {}, "sun": []} for m in range(1, 13)}
    for i, day in enumerate(daily["time"]):
        y, m = int(day[:4]), int(day[5:7])
        a = acc[m]
        hi, lo = daily["temperature_2m_max"][i], daily["temperature_2m_min"][i]
        rain, sun = daily["precipitation_sum"][i], daily["sunshine_duration"][i]
        if hi is not None:
            a["hi"].append(hi)
        if lo is not None:
            a["lo"].append(lo)
        if sun is not None:
            a["sun"].append(sun / 3600)
        if rain is not None:
            r = a["rain"].setdefault(y, [0.0, 0])
            r[0] += rain
            r[1] += rain >= 1
    rows = []
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    for m in range(1, 13):
        a = acc[m]
        years = list(a["rain"].values())
        rows.append({
            "thang": m, "cao": mean(a["hi"]), "thap": mean(a["lo"]),
            "mua_mm": round(sum(r[0] for r in years) / len(years)) if years else None,
            "ngay_mua": round(sum(r[1] for r in years) / len(years), 1) if years else None,
            "nang_gio": mean(a["sun"]),
        })
    return rows


def fetch(lat, lon):
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "start_date": START, "end_date": END,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,sunshine_duration",
        "timezone": "auto",
    })
    req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "flight-price-emailer climate build"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def main(argv):
    with open(os.path.join(ROOT, "diem-den.json"), encoding="utf-8") as f:
        dests = json.load(f)["destinations"]
    try:
        with open(OUT, encoding="utf-8") as f:
            out = json.load(f)
    except FileNotFoundError:
        out = {}
    only = set(argv)
    places = out.setdefault("places", {})
    for i, d in enumerate(dests):
        if only and d["code"] not in only:
            continue
        if i:
            time.sleep(3)
        try:
            data = fetch(d["lat"], d["lon"])
        except Exception as e:  # noqa: BLE001
            print(f"{d['code']}: failed ({e}); kept the old values", file=sys.stderr)
            continue
        places[d["code"]] = monthly(data["daily"])
        print(f"{d['code']}: ok")
    out["source"] = "Open-Meteo, dữ liệu thời tiết lịch sử (ERA5), trung bình " + START[:4] + "–" + END[:4]
    out["source_url"] = "https://open-meteo.com/"
    out["license"] = "CC BY 4.0"
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main(sys.argv[1:])
