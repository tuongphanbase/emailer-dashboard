#!/usr/bin/env python3
"""Build khi-hau.json: average weather of each month for every destination.

Run by hand, rarely (the averages hardly change): one request per destination
to Open-Meteo's historical weather API (free for non-commercial use, data
CC BY 4.0, https://open-meteo.com/), over the 10 full years START..END, with a
pause between requests so the server is not hammered. A "too many requests"
answer stops the run; the places still missing come on the next run.

    python tools/build_climate.py            # only places not in the file yet
    python tools/build_climate.py --all      # every place again
    python tools/build_climate.py DAD BKK    # only these (others kept)

The file is saved after each place, so a run that is cut short keeps what it
got, and the next run asks only for the places still missing.

Per month: mean daily high and low (°C), rain (mm in the month), days with at
least 1 mm of rain, and sunshine (hours a day).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://archive-api.open-meteo.com/v1/archive"
START, END = "2016-01-01", "2025-12-31"
OUT = os.path.join(ROOT, "khi-hau.json")
# A 10-year daily request counts as many calls in Open-Meteo's fair-use limit
# (the first full run got 429 after about 15 places), so space them out.
PAUSE = 20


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
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def save(out):
    out["source"] = "Open-Meteo, dữ liệu thời tiết lịch sử (ERA5), trung bình " + START[:4] + "–" + END[:4]
    out["source_url"] = "https://open-meteo.com/"
    out["license"] = "CC BY 4.0"
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)


def main(argv):
    with open(os.path.join(ROOT, "diem-den.json"), encoding="utf-8") as f:
        dests = json.load(f)["destinations"]
    try:
        with open(OUT, encoding="utf-8") as f:
            out = json.load(f)
    except FileNotFoundError:
        out = {}
    every = "--all" in argv
    only = {a for a in argv if not a.startswith("--")}
    places = out.setdefault("places", {})
    if only:
        todo = [d for d in dests if d["code"] in only]
    else:
        todo = [d for d in dests if every or d["code"] not in places]
    for i, d in enumerate(todo):
        if i:
            time.sleep(PAUSE)
        try:
            data = fetch(d["lat"], d["lon"])
        except urllib.error.HTTPError as e:
            print(f"{d['code']}: failed ({e}); kept the old values", file=sys.stderr, flush=True)
            if e.code == 429:
                print("Open-Meteo says too many requests: stopping, the rest comes on a later run.", flush=True)
                break
            continue
        except Exception as e:  # noqa: BLE001
            print(f"{d['code']}: failed ({e}); kept the old values", file=sys.stderr, flush=True)
            continue
        places[d["code"]] = monthly(data["daily"])
        save(out)
        print(f"{d['code']}: ok", flush=True)
    missing = [d["code"] for d in dests if d["code"] not in places]
    print(f"{len(places)} places saved; missing: {', '.join(missing) or 'none'}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
