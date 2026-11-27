"""Własny kolektor „teraz gra” dla polskich stacji.

Użycie:
    python collector/collect.py            # pętla, odpytywanie co 60 s
    python collector/collect.py --once -v  # jeden przebieg, wypisz co gra (test)

Każda stacja ma fetcher zwracający (artist, title) albo None (brak utworu: rozmowa, reklama, błąd).
Wpis do bazy trafia tylko, gdy utwór na stacji się zmienił.
"""
from __future__ import annotations

import argparse
import re
import socket
import sqlite3
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stations import FETCHERS, INTERVALS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "live.db"
INTERVAL = 60

# wpisy, które nie są piosenkami (dżingle, reklamy, serwisy, nazwy stacji)
# całe pole równe nazwie stacji / typowemu wypełniaczowi (pełne dopasowanie, żeby nie odrzucić np. „Live Forever”)
NOT_A_SONG = re.compile(
    r"(reklam[ay]?|advert\w*|jingiel|jingle|serwis( informacyjny)?|wiadomości|informacje|pogoda|news|"
    r"radio ?zet|rmf ?fm|rmf maxx|rmf classic|radio eska|eska|eska rock|vox ?fm|kiss ?fm|antyradio|"
    r"meloradio|chillizet|z[lł]ote przeboje|polskie radio|tr[oó]jka|jedynka|radio plus|radio 357|"
    r"radio nowy [sś]wiat|nowy [sś]wiat|na żywo|audycja|-|\.|\s*)",
    re.I,
)


def clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def is_song(artist: str, title: str) -> bool:
    if not artist or not title:
        return False
    if NOT_A_SONG.fullmatch(artist) or NOT_A_SONG.fullmatch(title):
        return False
    return len(artist) < 120 and len(title) < 160


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS live_plays(
            station TEXT, ts TEXT, artist TEXT, title TEXT,
            PRIMARY KEY(station, ts)
        );
        CREATE TABLE IF NOT EXISTS errors(station TEXT, ts TEXT, msg TEXT);
        """
    )
    return con


def last_song(con, station):
    r = con.execute(
        "SELECT artist, title, ts FROM live_plays WHERE station=? ORDER BY ts DESC LIMIT 1", (station,)
    ).fetchone()
    return r


TS_RE = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d")
_last_run: dict = {}


def run_one(slug):
    try:
        res = FETCHERS[slug]()
        if res is None:
            return slug, None, None
        if isinstance(res, list):  # historia: lista (artist, title, start)
            hist = [(clean(a), clean(t), ts) for a, t, ts in res if ts and TS_RE.fullmatch(ts)]
            return slug, [h for h in hist if is_song(h[0], h[1])], None
        a, t = clean(res[0]), clean(res[1])
        start = res[2] if len(res) > 2 and res[2] and TS_RE.fullmatch(res[2]) else None
        return slug, (a, t, start) if is_song(a, t) else None, None
    except Exception as e:  # noqa: BLE001
        return slug, None, f"{type(e).__name__}: {e}"[:300]


def tick(con, verbose=False):
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    due = [s for s in FETCHERS if time.time() - _last_run.get(s, 0) >= INTERVALS.get(s, 0)]
    for s in due:
        _last_run[s] = time.time()
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(run_one, due))
    for slug, song, err in results:
        if err:
            con.execute("INSERT INTO errors VALUES(?,?,?)", (slug, now, err))
            if verbose:
                print(f"  {slug:16s} BŁĄD {err}")
            continue
        if isinstance(song, list):
            con.executemany("INSERT OR IGNORE INTO live_plays VALUES(?,?,?,?)", [(slug, ts, a, t) for a, t, ts in song])
            if verbose:
                print(f"  {slug:16s} [historia {len(song)}] " + (f"{song[0][0]} - {song[0][1]} @{song[0][2]}" if song else "pusta"))
            continue
        if verbose:
            print(f"  {slug:16s} {song[0] + ' - ' + song[1] + (' @' + song[2] if song[2] else '') if song else '(nie piosenka)'}")
        if not song:
            continue
        prev = last_song(con, slug)
        if prev and (prev[0].lower(), prev[1].lower()) == (song[0].lower(), song[1].lower()):
            continue  # ten sam utwór nadal gra
        ts = song[2] or now  # czas startu ze źródła, jeśli jest; inaczej moment wykrycia
        if prev and song[2] and song[2] == prev[2]:
            continue
        con.execute("INSERT OR IGNORE INTO live_plays VALUES(?,?,?,?)", (slug, ts, song[0], song[1]))
    con.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    socket.setdefaulttimeout(20)
    con = db()
    if a.once:
        tick(con, verbose=True)
        return
    print(f"Kolektor: {len(FETCHERS)} stacji, co {INTERVAL} s -> {DB}", flush=True)
    while True:
        t0 = time.time()
        try:
            tick(con, a.verbose)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        time.sleep(max(5, INTERVAL - (time.time() - t0)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    main()
