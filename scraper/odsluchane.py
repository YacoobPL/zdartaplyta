"""Pobieranie historycznych playlist z odsluchane.eu do SQLite.

Użycie:
    python scraper/odsluchane.py --from 2026-10-25 --to 2026-11-23
    python scraper/odsluchane.py --parse-only      # tylko przelicz bazę z zapisanych HTML
    python scraper/odsluchane.py --update          # do harmonogramu: odśwież dziś/wczoraj

Serwis zwraca maksymalnie ~8 h na zapytanie, więc doba = 3 bloki: 0-8, 8-16, 16-0.
Surowe HTML trafiają do data/raw/<stacja>/<data>_<blok>.html (cache, nie pobieramy drugi raz).
"""
from __future__ import annotations

import argparse
import html
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import urllib.request

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "radio.db"

# slug -> (id w odsluchane.eu, nazwa wyświetlana)
STATIONS = {
    "rmf_fm": (2, "RMF FM"),
    "radio_zet": (1, "Radio ZET"),
    "eska": (3, "Radio Eska"),
    "vox_fm": (30, "VOX FM"),
    "zlote_przeboje": (9, "Złote Przeboje"),
    "antyradio": (5, "Antyradio"),
    "rmf_maxx": (4, "RMF MAXX"),
    "meloradio": (51, "Meloradio"),
    "chillizet": (40, "Chillizet"),
    "radio_plus": (8, "Radio Plus"),
    "eska_rock": (10, "Eska Rock"),
    "rmf_classic": (6, "RMF Classic"),
    "kiss_fm": (539, "KISS FM"),
    "jedynka": (46, "PR Jedynka"),
    "trojka": (48, "PR Trójka"),
    "radio_357": (390, "Radio 357"),
    "nowy_swiat": (105, "Radio Nowy Świat"),
}
BLOCKS = [(0, 8), (8, 16), (16, 0)]
UA = "Mozilla/5.0 (radio-rotation-research; non-commercial)"
DELAY = 1.0  # sekundy przerwy na wątek między zapytaniami

ROW_RE = re.compile(
    r"<td>(\d{2}):(\d{2})</td>\s*<td>\s*<a href=\"https://www\.odsluchane\.eu/utwor/(\d+)/[^\"]*\"[^>]*>(.*?)</a>",
    re.S,
)


def raw_path(slug: str, d: date, block: tuple[int, int]) -> Path:
    return RAW / slug / f"{d.isoformat()}_{block[0]:02d}-{block[1]:02d}.html"


def fetch(slug: str, d: date, block: tuple[int, int], force: bool = False) -> str:
    p = raw_path(slug, d, block)
    if not force and p.exists() and p.stat().st_size > 1000:
        return "cache"
    sid = STATIONS[slug][0]
    url = (
        f"https://www.odsluchane.eu/szukaj.php?r={sid}&date={d:%d-%m-%Y}"
        f"&time_from={block[0]}&time_to={block[1]}"
    )
    err: Exception | None = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read().decode("utf-8", "replace")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")
            time.sleep(DELAY)
            return "ok"
        except Exception as e:  # noqa: BLE001
            time.sleep(5 * (attempt + 1))
            err = e
    return f"ERR {err}"


def parse_file(p: Path):
    """Zwraca listę (ts_local, song_id, artist, title)."""
    d = date.fromisoformat(p.name[:10])
    start = int(p.name[11:13])
    s = p.read_text(encoding="utf-8")
    out = []
    for hh, mm, song_id, name in ROW_RE.findall(s):
        h = int(hh)
        if h < start:
            continue  # zabezpieczenie: 00:xx następnego dnia należy do jego bloku 0-8
        day = d
        name = html.unescape(re.sub(r"\s+", " ", name)).strip()
        artist, _, title = name.partition(" - ")
        ts = datetime(day.year, day.month, day.day, h, int(mm))
        out.append((ts.isoformat(sep=" ", timespec="minutes"), int(song_id), artist.strip(), title.strip()))
    return out


def block_range(p: Path) -> tuple[str, str]:
    """Zakres czasu, który obejmuje plik bloku, np. 2026-10-20_16-00.html -> 16:00 .. 00:00 następnego dnia."""
    d = datetime.combine(date.fromisoformat(p.name[:10]), datetime.min.time())
    h0, h1 = int(p.name[11:13]), int(p.name[14:16])
    t0, t1 = d + timedelta(hours=h0), d + timedelta(hours=h1 if h1 else 24)
    return t0.isoformat(sep=" ", timespec="minutes"), t1.isoformat(sep=" ", timespec="minutes")


def build_db(full: bool = False) -> None:
    """Dopisuje do bazy wiersze z plików HTML zmienionych od poprzedniego przebiegu.

    Baza jest trwała, więc surowe pliki starsze niż --prune-raw dni można usuwać bez utraty historii.
    Blok pobrany ponownie zastępuje swoje wcześniejsze wiersze (wynik jest taki sam jak przy budowie od zera).
    full=True (--rebuild) kasuje tabelę i buduje ją ze wszystkich zapisanych plików.
    """
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    if full:
        con.executescript("DROP TABLE IF EXISTS plays; DROP TABLE IF EXISTS meta;")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS plays(
            station TEXT, ts TEXT, song_id INTEGER, artist TEXT, title TEXT, source TEXT,
            PRIMARY KEY(station, ts, song_id)
        );
        CREATE TABLE IF NOT EXISTS stations(slug TEXT PRIMARY KEY, name TEXT, src_id INTEGER);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
        """
    )
    con.execute("DELETE FROM stations")
    con.executemany("INSERT INTO stations VALUES(?,?,?)", [(k, v[1], v[0]) for k, v in STATIONS.items()])
    row = con.execute("SELECT value FROM meta WHERE key='last_parse'").fetchone()
    since = float(row[0]) - 120 if row else 0.0  # 2 min zapasu na pliki zapisywane w trakcie poprzedniego przebiegu
    started = time.time()
    n = files = 0
    for slug in STATIONS:
        for p in sorted((RAW / slug).glob("*.html")):
            if p.stat().st_mtime < since:
                continue
            rows = parse_file(p)
            t0, t1 = block_range(p)
            con.execute("DELETE FROM plays WHERE station=? AND ts>=? AND ts<? AND source='odsluchane'", (slug, t0, t1))
            con.executemany(
                "INSERT OR IGNORE INTO plays VALUES(?,?,?,?,?, 'odsluchane')",
                [(slug, *r) for r in rows],
            )
            n += len(rows)
            files += 1
    con.execute("INSERT OR REPLACE INTO meta VALUES('last_parse', ?)", (str(started),))
    con.commit()
    total = con.execute("SELECT count(*) FROM plays").fetchone()[0]
    print(f"Sparsowano {files} plików ({n} wierszy), w bazie {total} wierszy")
    if full or not since:
        for slug, c, mn, mx in con.execute(
            "SELECT station, count(*), min(ts), max(ts) FROM plays GROUP BY station ORDER BY 2 DESC"
        ):
            print(f"  {slug:16s} {c:6d}  {mn} .. {mx}")
    con.close()


def prune_raw(keep_days: int) -> None:
    """Usuwa surowe pliki HTML starsze niż keep_days dni. Wiersze z nich zostają w bazie."""
    limit = (date.today() - timedelta(days=keep_days)).isoformat()
    n = 0
    for p in RAW.glob("*/*.html"):
        if p.name[:10] < limit:
            p.unlink()
            n += 1
    if n:
        print(f"Usunięto {n} surowych plików sprzed {limit}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="d_from", default="2026-10-25")
    ap.add_argument("--to", dest="d_to", default="2026-11-23")
    ap.add_argument("--stations", default=",".join(STATIONS))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--parse-only", action="store_true")
    ap.add_argument("--rebuild", action="store_true", help="zbuduj bazę od zera ze wszystkich zapisanych plików HTML")
    ap.add_argument("--prune-raw", type=int, metavar="DNI", default=0,
                    help="usuń surowe pliki HTML starsze niż DNI dni (co najmniej 36); historia zostaje w bazie")
    ap.add_argument("--update", action="store_true",
                    help="tryb bieżący: pobierz od nowa wczoraj i dziś, dociągnij brakujące dni z ostatnich 35")
    a = ap.parse_args()
    if a.prune_raw and a.prune_raw < 36:
        ap.error("--prune-raw musi wynosić co najmniej 36, bo --update sięga 35 dni wstecz")
    if a.update:
        a.d_to = date.today().isoformat()
        a.d_from = (date.today() - timedelta(days=35)).isoformat()

    def needs_refresh(slug: str, d: date, b: tuple[int, int]) -> bool:
        """Plik w cache jest niekompletny, jeśli zapisano go przed końcem bloku (+15 min zapasu)."""
        p = raw_path(slug, d, b)
        if not p.exists():
            return False  # i tak zostanie pobrany
        block_end = datetime.combine(d, datetime.min.time()) + timedelta(hours=b[1] if b[1] else 24, minutes=15)
        return datetime.fromtimestamp(p.stat().st_mtime) < block_end


    if not a.parse_only:
        d0, d1 = date.fromisoformat(a.d_from), date.fromisoformat(a.d_to)
        jobs = []
        d = d0
        while d <= d1:
            for slug in a.stations.split(","):
                for b in BLOCKS:
                    if datetime.combine(d, datetime.min.time()) + timedelta(hours=b[0]) > datetime.now():
                        continue  # blok z przyszłości
                    jobs.append((slug, d, b))
            d += timedelta(days=1)
        print(f"{len(jobs)} zapytań", flush=True)
        done = 0
        fetched = errors = 0
        with ThreadPoolExecutor(a.workers) as ex:
            for job, res in zip(jobs, ex.map(lambda j: fetch(*j, force=needs_refresh(*j)), jobs)):
                done += 1
                fetched += res == "ok"
                if res.startswith("ERR"):
                    errors += 1
                    print("  ", job[0], job[1], job[2], res, flush=True)
                if done % 100 == 0:
                    print(f"  {done}/{len(jobs)}", flush=True)
    else:
        fetched = errors = 0
    build_db(full=a.rebuild)
    if a.prune_raw:
        prune_raw(a.prune_raw)
    if errors and not fetched:
        print(f"Żadne z {errors} pobrań się nie udało: archiwum nie odpowiada albo blokuje ten adres.", flush=True)
        sys.exit(2)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    main()
