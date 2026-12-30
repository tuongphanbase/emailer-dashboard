#!/usr/bin/env python3
"""Copy botkit.py and botchart.py (with their tests) from this repo into the bots.

Usage, from the emailer-dashboard folder, with the bot repos cloned next to it:

    python tools/sync_botkit.py ..           # stamp the checksum, copy to every bot
    python tools/sync_botkit.py .. --check   # only report which copies differ

botkit.py goes to the repos in BOTS below, plus any folder passed with --add.
botchart.py (the history chart) goes to the repos in CHART_BOTS.
A bot folder that isn't cloned is skipped and named in the output.

The first line of each file is "# botkit-sha256: <hash of the rest>" (or
"# botchart-sha256: ..."). tests/test_botkit.py and tests/test_botchart.py
check it, so a copy edited by hand fails its tests.
"""
import argparse
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The bots that use botkit. Add a repo here once it imports botkit.
BOTS = [
    "9gag-meme-emailer",
    "apps-gone-free-emailer",
    "currency-rate-emailer",
    "gold-price-emailer",
    "house-price-emailer",
    "interest-rate-emailer",
    "phone-tablet-price-emailer",
    "reddit-top-post-emailer",
    "tech-price-mailer",
    "vn-stock-price-emailer",
    "air-quality-emailer",
    "fuel-price-emailer",
    "law-news-emailer",
    "nong-lich-emailer",
    "ca-dao",
    "am-lich",
    "train-price-emailer",
    "air-quality-emailer/thien-tai",  # the disaster alert bot, a folder of air-quality-emailer for now
]

# The bots that draw a history chart.
CHART_BOTS = [
    "air-quality-emailer",
    "currency-rate-emailer",
    "fuel-price-emailer",
    "gold-price-emailer",
    "house-price-emailer",
    "interest-rate-emailer",
    "phone-tablet-price-emailer",
    "tech-price-mailer",
    "vn-stock-price-emailer",
]


def body_hash(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def stamp(text, module="botkit"):
    """Return text with its first line set to the checksum of the rest."""
    header = f"# {module}-sha256: "
    first, _, rest = text.partition("\n")
    if not first.startswith(header):
        rest = text
    return f"{header}{body_hash(rest)}\n{rest}"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", help="folder that holds the bot repo clones")
    parser.add_argument("--check", action="store_true", help="report only, change nothing")
    parser.add_argument("--add", action="append", default=[], help="another bot folder name")
    args = parser.parse_args(argv)

    shared = {}  # module -> [(path inside a bot, text)]
    for module in ("botkit", "botchart"):
        source_path = os.path.join(HERE, f"{module}.py")
        source = stamp(read(source_path), module)
        if not args.check and source != read(source_path):
            write(source_path, source)
            print(f"emailer-dashboard/{module}.py: checksum updated")
        test_name = os.path.join("tests", f"test_{module}.py")
        shared[module] = [(f"{module}.py", source), (test_name, read(os.path.join(HERE, test_name)))]

    differ = 0
    kit_bots = BOTS + args.add
    for bot in kit_bots + [b for b in CHART_BOTS if b not in kit_bots]:
        folder = os.path.join(args.root, bot)
        if not os.path.isdir(folder):
            print(f"{bot}: not cloned, skipped")
            continue
        files = (shared["botkit"] if bot in kit_bots else []) + (shared["botchart"] if bot in CHART_BOTS else [])
        targets = [(os.path.join(folder, name), text) for name, text in files]
        changed = [p for p, text in targets if not os.path.exists(p) or read(p) != text]
        if not changed:
            print(f"{bot}: up to date")
            continue
        differ += 1
        names = ", ".join(os.path.relpath(p, folder) for p in changed)
        if args.check:
            print(f"{bot}: differs ({names})")
            continue
        for path, text in targets:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write(path, text)
        print(f"{bot}: copied ({names})")

    if args.check and differ:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
