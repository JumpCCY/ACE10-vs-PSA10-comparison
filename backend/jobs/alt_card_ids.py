#!/usr/bin/env python3
"""
alt_card_ids.py - save every graded Pokemon card on alt.xyz, with its Alt ID, to a CSV.

    pip install requests
    python alt_card_ids.py

It makes two files:
  alt_card_ids.csv  one row per card: Alt ID, set, language, card name, number, Pokemon,
                    variety, year, graded copies, and a link to the card's page on Alt
  alt_sets.csv      every set name Alt uses, with its language and how many cards are in it
                    (use it to match your own set names to Alt's spellings)

Only English and Japanese cards are saved (change KEEP_LANGUAGES below to keep others).
The language is read from words in Alt's set and card names ("Japanese", "German", ...);
cards with no language word are marked English.

About 290 requests with a 1-second pause between them, so roughly 5-10 minutes.
If Alt refuses or something keeps failing, it stops and keeps what it has saved so far.
"""
import csv
import os
import re
import time
import uuid
from collections import Counter

import requests

# backend/data, worked out from where this file is, so it works from any folder
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")

# ---------------- settings you can change ----------------
MIN_POP = 1                # only cards graded at least this many times (1 = graded at least once)
KEEP_LANGUAGES = {"English", "Japanese"}   # set to None to keep every language
CATEGORY = "POKEMON_CARDS"
OUT_CARDS = os.path.join(DATA_DIR, "alt_card_ids.csv")
OUT_SETS = os.path.join(DATA_DIR, "alt_sets.csv")
PAUSE = 1.0                # seconds to wait between requests
PER_PAGE = 250             # the most cards the search gives per request
# ----------------------------------------------------------

GQL_URL = "https://alt-platform-server.production.internal.onlyalt.com/graphql/SearchServiceConfig"
HEADERS = {
    "origin": "https://alt.xyz",
    "referer": "https://alt.xyz/",
    "allow-read-replica": "true",
    "user-agent": "jjump",
}
FIELDS = "id,brand,name,cardNumber,subject,variety,year,pop"

session = requests.Session()
session.headers.update(HEADERS)
search_key = None   # filled in by get_search_key()


LANGUAGES = {   # word in Alt's set or card name -> language
    "japanese": "Japanese", "jpn": "Japanese", "german": "German", "italian": "Italian",
    "french": "French", "spanish": "Spanish", "portuguese": "Portuguese", "chinese": "Chinese",
    "korean": "Korean", "thai": "Thai", "indonesian": "Indonesian", "dutch": "Dutch",
    "polish": "Polish", "russian": "Russian",
}
LANG_RE = re.compile(r"\b(" + "|".join(LANGUAGES) + r")\b", re.I)


def language_of(brand, name):
    """Alt has no language field, so read it from the set and card name.
    No language word means English (Alt only writes the language for non-English cards)."""
    m = LANG_RE.search(f"{brand or ''} {name or ''}")
    return LANGUAGES[m.group(1).lower()] if m else "English"


class Stop(Exception):
    """Something went wrong that retrying won't fix."""


def get_search_key():
    """Ask Alt for the search address and a key. The key lasts about 10 minutes."""
    query = ("query SearchServiceConfig { serviceConfig { search { assetSearch { "
             "clientConfig { nodes { host port protocol } apiKey } collectionName expiresAt } } } }")
    r = session.post(GQL_URL, json={"operationName": "SearchServiceConfig", "variables": {}, "query": query},
                     headers={"idempotency-key": str(uuid.uuid4())}, timeout=60)
    if r.status_code != 200:
        raise Stop(f"Getting the search key failed: HTTP {r.status_code}\n{r.text[:300]}")
    cfg = r.json()["data"]["serviceConfig"]["search"]["assetSearch"]
    node = cfg["clientConfig"]["nodes"][0]
    return {
        "url": f"{node['protocol']}://{node['host']}:{node['port']}/collections/{cfg['collectionName']}/documents/search",
        "key": cfg["clientConfig"]["apiKey"],
        "expires": cfg.get("expiresAt") or time.time() + 300,
    }


def search_page(page):
    """One page of the card list. Gets a fresh key when needed, retries short failures."""
    global search_key
    for attempt in range(4):
        if search_key is None or search_key["expires"] - 60 < time.time():
            search_key = get_search_key()
        params = {
            "q": "*",                                                 # every card...
            "filter_by": f"category:={CATEGORY} && pop:>={MIN_POP}",  # ...that is Pokemon and graded
            "sort_by": "pop:desc",                                    # most-graded first
            "per_page": PER_PAGE,
            "page": page,
            "include_fields": FIELDS,                                 # only the columns we need
        }
        try:
            r = session.get(search_key["url"], params=params,
                            headers={"X-TYPESENSE-API-KEY": search_key["key"]}, timeout=60)
        except requests.RequestException as e:
            wait = 5 * 2 ** attempt
            print(f"  page {page}: {type(e).__name__}, trying again in {wait}s")
            time.sleep(wait)
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code == 401:              # key expired: get a new one and try again
            search_key = None
            continue
        if r.status_code in (403, 429):       # Alt said no / too many requests: stop, don't push
            raise Stop(f"Alt refused the request (HTTP {r.status_code}). Stopping.\n{r.text[:300]}")
        wait = 5 * 2 ** attempt
        print(f"  page {page}: HTTP {r.status_code}, trying again in {wait}s")
        time.sleep(wait)
    raise Stop(f"Page {page} failed 4 times in a row. Stopping.")


def main():
    seen = set()          # Alt IDs already looked at, so no card is saved twice
    saved = 0             # cards written to the CSV (after the language filter)
    sets = Counter()      # (set name, language) -> number of cards
    found = 0
    stopped = False
    os.makedirs(DATA_DIR, exist_ok=True)
    # utf-8-sig makes Excel show accents correctly (Pokémon, not PokÃ©mon)
    with open(OUT_CARDS, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["alt_id", "set", "language", "name", "number", "pokemon", "variety", "year",
                    "graded_copies", "alt_link"])
        page = 1
        try:
            while True:
                data = search_page(page)
                found = data.get("found", 0)
                hits = data.get("hits", [])
                for h in hits:
                    d = h["document"]
                    if d["id"] in seen:
                        continue
                    seen.add(d["id"])
                    lang = language_of(d.get("brand"), d.get("name"))
                    if KEEP_LANGUAGES and lang not in KEEP_LANGUAGES:
                        continue      # e.g. German, Italian, Korean: skip
                    saved += 1
                    sets[(d.get("brand") or "", lang)] += 1
                    w.writerow([d["id"], d.get("brand"), lang,
                                d.get("name"), d.get("cardNumber"), d.get("subject"),
                                d.get("variety"), d.get("year"), d.get("pop"),
                                f"https://alt.xyz/itm/{d['id']}/research"])
                f.flush()     # save to disk after every page
                total_pages = -(-found // PER_PAGE)
                print(f"page {page}/{total_pages}: {len(seen):,} cards checked, {saved:,} saved")
                if len(hits) < PER_PAGE or page * PER_PAGE >= found:
                    break
                page += 1
                time.sleep(PAUSE)
        except Stop as e:
            stopped = True
            print(f"\n{e}\nThe {saved:,} cards saved so far are in {OUT_CARDS}.")

    with open(OUT_SETS, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["set", "language", "cards"])
        for (name, lang), n in sorted(sets.items(), key=lambda x: (-x[1], x[0])):
            w.writerow([name, lang, n])

    kept = ", ".join(sorted(KEEP_LANGUAGES)) if KEEP_LANGUAGES else "all languages"
    print(f"\nDone: checked {len(seen):,} cards, saved {saved:,} ({kept}) in {OUT_CARDS}, "
          f"{len(sets):,} set rows in {OUT_SETS}.")
    if found and len(seen) < found and not stopped:
        print(f"Note: Alt said {found:,} cards match, {found - len(seen):,} were never seen. "
              "Cards can move between pages while Alt updates its counts; running it again usually fixes this.")


if __name__ == "__main__":
    main()
