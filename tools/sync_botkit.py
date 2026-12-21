#!/usr/bin/env python3
"""Copy botkit.py (and tests/test_botkit.py) from this repo into every bot.

Usage, from the emailer-dashboard folder, with the bot repos cloned next to it:

    python tools/sync_botkit.py ..           # stamp the checksum, copy to every bot
    python tools/sync_botkit.py .. --check   # only report which copies differ

The bots are the repos in BOTS below, plus any folder passed with --add.
A bot folder that isn't cloned is skipped and named in the output.

The first line of botkit.py is "# botkit-sha256: <hash of the rest>".
tests/test_botkit.py checks it, so a copy edited by hand fails its tests.
"""
import argparse
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(HERE, "botkit.py")
TEST_SOURCE = os.path.join(HERE, "tests", "test_botkit.py")
HEADER = "# botkit-sha256: "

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
]


def body_hash(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def stamp(text):
    """Return text with its first line set to the checksum of the rest."""
    first, _, rest = text.partition("\n")
    if not first.startswith(HEADER):
        rest = text
    return f"{HEADER}{body_hash(rest)}\n{rest}"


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

    source = stamp(read(SOURCE))
    test_source = read(TEST_SOURCE)
    if not args.check and source != read(SOURCE):
        write(SOURCE, source)
        print("emailer-dashboard/botkit.py: checksum updated")

    differ = 0
    for bot in BOTS + args.add:
        folder = os.path.join(args.root, bot)
        if not os.path.isdir(folder):
            print(f"{bot}: not cloned, skipped")
            continue
        targets = [(os.path.join(folder, "botkit.py"), source),
                   (os.path.join(folder, "tests", "test_botkit.py"), test_source)]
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
