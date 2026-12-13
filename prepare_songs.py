#!/usr/bin/env python3
"""Turn a Spotify playlist export into songs.csv, ready for make_cards.py.

Input: a CSV exported with https://exportify.net (or any CSV with columns
artist, title, year and spotify -- a track link or ID).

For every song it:
  * finds the matching Deezer track (for the 30 s preview mode),
  * looks up the original release year on MusicBrainz, because Spotify
    often reports the year of a remaster or compilation,
  * cleans "- Remastered 2011" style suffixes from titles,
  * marks rows that deserve a manual look in the "check" column.

Usage:
  python prepare_songs.py my_playlist.csv -o songs.csv
"""

import argparse
import csv
import json
import os
import re
import sys
import time

import requests

USER_AGENT = "DIY-Music-Timeline-Cards/1.0 (https://github.com/)"
CACHE_FILE = ".api_cache.json"

COLUMN_ALIASES = {
    "spotify": ["track uri", "spotify id", "track id", "spotify", "spotify_id", "uri", "link", "url"],
    "title": ["track name", "title", "name", "song"],
    "artist": ["artist name(s)", "artist names", "artist", "artists"],
    "date": ["release date", "album release date", "year", "date"],
    "isrc": ["isrc"],
}

VERSION_WORDS = (
    r"remaster(ed)?|single version|radio edit|radio version|mono|stereo|"
    r"deluxe|anniversary|original mix|album version|\d{4} mix"
)
SUFFIX_DASH = re.compile(r"\s+-\s+[^-]*\b(" + VERSION_WORDS + r")\b.*$", re.I)
SUFFIX_PAREN = re.compile(r"\s*[(\[][^)\]]*\b(" + VERSION_WORDS + r")\b[^)\]]*[)\]]", re.I)


class Api:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.cache = {}
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, encoding="utf-8") as f:
                self.cache = json.load(f)
        self.last_mb_call = 0.0

    def get(self, url, params=None, musicbrainz=False):
        key = url + "?" + json.dumps(params or {}, sort_keys=True)
        if key in self.cache:
            return self.cache[key]
        if musicbrainz:
            # MusicBrainz allows one request per second.
            wait = 1.1 - (time.time() - self.last_mb_call)
            if wait > 0:
                time.sleep(wait)
            self.last_mb_call = time.time()
        for attempt in range(3):
            try:
                r = self.session.get(url, params=params, timeout=15)
                if r.status_code == 503 or r.status_code == 429:
                    time.sleep(2 + attempt * 2)
                    continue
                data = r.json() if r.status_code == 200 else None
                self.cache[key] = data
                return data
            except (requests.RequestException, ValueError):
                time.sleep(1 + attempt)
        return None

    def save(self):
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.cache, f)


def find_column(fieldnames, kind):
    lowered = {name.strip().lower(): name for name in fieldnames}
    for alias in COLUMN_ALIASES[kind]:
        if alias in lowered:
            return lowered[alias]
    return None


def spotify_id(value):
    value = (value or "").strip()
    m = re.search(r"(?:track[/:])([A-Za-z0-9]{22})", value)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9]{22}", value):
        return value
    return ""


def clean_title(title):
    title = SUFFIX_DASH.sub("", title)
    title = SUFFIX_PAREN.sub("", title)
    return title.strip()


def first_artist(artists):
    return re.split(r",|;| feat\.? | ft\.? | & ", artists, maxsplit=1)[0].strip()


def normalize(text):
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def year_of(date):
    m = re.match(r"(\d{4})", date or "")
    return int(m.group(1)) if m else None


def musicbrainz_year(api, isrc, artist, title):
    years = []
    if isrc:
        data = api.get(f"https://musicbrainz.org/ws/2/isrc/{isrc}", {"fmt": "json"}, musicbrainz=True)
        for rec in (data or {}).get("recordings", []):
            y = year_of(rec.get("first-release-date"))
            if y:
                years.append(y)

    query = f'recording:"{title}" AND artist:"{artist}"'
    data = api.get("https://musicbrainz.org/ws/2/recording",
                   {"query": query, "fmt": "json", "limit": 25}, musicbrainz=True)
    want_title, want_artist = normalize(title), normalize(artist)
    for rec in (data or {}).get("recordings", []):
        if rec.get("score", 0) < 80 or normalize(rec.get("title", "")) != want_title:
            continue
        credit = normalize(" ".join(c.get("name", "") for c in rec.get("artist-credit", [])))
        if want_artist not in credit:
            continue
        y = year_of(rec.get("first-release-date"))
        if y:
            years.append(y)
    return min(years) if years else None


def deezer_id(api, isrc, artist, title):
    if isrc:
        track = api.get(f"https://api.deezer.com/track/isrc:{isrc}")
        if track and not track.get("error") and track.get("readable") and track.get("preview"):
            return str(track["id"])
    for query in (f'artist:"{artist}" track:"{title}"', f"{artist} {title}"):
        data = api.get("https://api.deezer.com/search", {"q": query, "limit": 10})
        for track in (data or {}).get("data", []):
            if track.get("readable") and track.get("preview"):
                return str(track["id"])
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help="playlist CSV (e.g. from exportify.net)")
    parser.add_argument("-o", "--output", default="songs.csv")
    parser.add_argument("--no-musicbrainz", action="store_true", help="trust Spotify's release years")
    parser.add_argument("--no-deezer", action="store_true", help="skip the Deezer lookup")
    args = parser.parse_args()

    with open(args.input, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols = {kind: find_column(reader.fieldnames, kind) for kind in COLUMN_ALIASES}
        rows = list(reader)

    missing = [k for k in ("title", "artist") if not cols[k]]
    if missing:
        sys.exit(f"Could not find column(s) {missing} in {args.input}. Columns: {reader.fieldnames}")

    api = Api()
    out = []
    try:
        for i, row in enumerate(rows, 1):
            artist_full = row[cols["artist"]].replace(";", ", ").strip()
            raw_title = row[cols["title"]].strip()
            title = clean_title(raw_title)
            artist = first_artist(artist_full)
            isrc = row[cols["isrc"]].strip() if cols["isrc"] else ""
            sid = spotify_id(row[cols["spotify"]]) if cols["spotify"] else ""
            spotify_year = year_of(row[cols["date"]]) if cols["date"] else None

            original = None if args.no_musicbrainz else musicbrainz_year(api, isrc, artist, title)
            did = "" if args.no_deezer else deezer_id(api, isrc, artist, title)

            candidates = [y for y in (spotify_year, original) if y]
            year = min(candidates) if candidates else ""

            checks = []
            if not year:
                checks.append("no year")
            elif spotify_year and original and original != spotify_year:
                checks.append(f"Spotify says {spotify_year}, MusicBrainz {original}, used {year}")
            elif not args.no_musicbrainz and not original:
                checks.append("not found on MusicBrainz")
            if title != raw_title:
                checks.append(f'title was "{raw_title}"')
            if not sid:
                checks.append("no Spotify ID")
            if not args.no_deezer and not did:
                checks.append("not on Deezer")

            out.append({
                "artist": artist_full,
                "title": title,
                "year": year,
                "spotify_id": sid,
                "deezer_id": did,
                "check": "; ".join(checks),
            })
            flag = "  <-- check" if checks else ""
            print(f"[{i}/{len(rows)}] {year or '????'}  {artist_full} - {title}{flag}")
            if i % 10 == 0:
                api.save()
    finally:
        api.save()

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["artist", "title", "year", "spotify_id", "deezer_id", "check"])
        writer.writeheader()
        writer.writerows(out)

    flagged = sum(1 for r in out if r["check"])
    print(f"\nWrote {len(out)} songs to {args.output}. {flagged} rows have notes in the 'check' column.")


if __name__ == "__main__":
    main()
