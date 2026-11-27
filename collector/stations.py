"""Fetchery „teraz gra” dla poszczególnych stacji. Każdy zwraca (artist, title) albo None."""
from __future__ import annotations

import gzip
import html
import json
import re
import threading
import time
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


def get(url: str, headers: dict | None = None, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or raw[:2] == bytes((0x1F, 0x8B)):
            raw = gzip.decompress(raw)
        return raw.decode("utf-8", "replace")


def get_json(url: str, headers: dict | None = None):
    return json.loads(get(url, headers))


def icy(stream_url: str, max_bytes: int = 256_000) -> str | None:
    """Czyta StreamTitle z metadanych ICY strumienia audio."""
    req = urllib.request.Request(stream_url, headers={"User-Agent": UA, "Icy-MetaData": "1"})
    with urllib.request.urlopen(req, timeout=15) as r:
        metaint = int(r.headers.get("icy-metaint") or 0)
        if not metaint or metaint > max_bytes:
            return None
        r.read(metaint)
        n = r.read(1)[0] * 16
        meta = r.read(n).decode("utf-8", "replace") if n else ""
    m = re.search(r"StreamTitle='(.*?)';", meta)
    return m.group(1) if m else None


def split_dash(s: str | None):
    if not s or " - " not in s:
        return None
    a, _, t = s.partition(" - ")
    return a, t


_cache: dict = {}
_lock = threading.Lock()


def cached(key: str, ttl: float, fn):
    """Jedno pobranie współdzielone przez kilka stacji w obrębie przebiegu."""
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        _cache[key] = (time.time(), val)
        return val


# --- RMF (rmfon.pl): jeden JSON dla wszystkich stacji; bywa HTTP 204 / pusty -> ponów
def _rmf_all():
    for _ in range(3):
        body = get("https://www.rmfon.pl/stacje/ajax_playing_main.txt")
        if body.strip():
            return json.loads(body)
        time.sleep(3)
    raise RuntimeError("rmfon: pusta odpowiedź")


def rmf(key: str):
    def f():
        d = cached("rmf", 20, _rmf_all).get(key) or {}
        a, t = html.unescape(d.get("name") or ""), html.unescape(d.get("utwor") or "")
        return (a, t) if a and t else None
    return f


# --- Eurozet (rds.eurozet.pl): JSONP rdsData({...}); now.startDate = czas lokalny startu utworu
def eurozet(name: str):
    def f():
        body = get(f"https://rds.eurozet.pl/reader/var/{name}.json")
        d = json.loads(body[body.index("(") + 1: body.rindex(")")])["now"]
        return d.get("artist"), d.get("title"), d.get("startDate")
    return f


# --- Grupa ZPR (Eska, Eska Rock, VOX): front-api; grany utwór = current albo futures[0]
def zpr(stream_id: int):
    def f():
        d = get_json(f"https://front-api.grupazprmedia.pl/music/v2/now_playing/{stream_id}/")
        item = d.get("current") or (d.get("futures") or [None])[0]
        if not item:
            return None
        return " & ".join(item.get("artists") or []), item.get("name")
    return f


# --- Tuba.fm (Agora: Złote Przeboje, KISS FM): [0] = na antenie, [1] = zaraz
def tuba(station_id: int):
    def f():
        d = get_json(f"https://fm.tuba.pl/api3/onStation?limit=2&format=json&id={station_id}")
        if not d:
            return None
        return d[0].get("artist_name"), d[0].get("song_title")
    return f


# --- Radio 357: "s" = "Artist - Title", "t" = start (czas lokalny)
def r357():
    d = get_json("https://stream.radio357.pl/now/playing.json")
    at = split_dash(d.get("s"))
    return (at[0], at[1], d.get("t")) if at else None


# --- Fetchery HISTORII: zwracają listę (artist, title, start_ts); wszystkie wpisy trafiają do bazy
def nowy_swiat():
    s = get("https://nowyswiat.online/playlista")
    out = []
    for m in re.finditer(
        r'rns-vote-list-element"[^>]*data-date="([^"]+)".*?rns-vote-title"[^>]*>(.*?)</h2>.*?rns-vote-names"[^>]*>(.*?)</div>',
        s, re.S,
    ):
        out.append((html.unescape(re.sub("<[^>]+>", "", m.group(3))), html.unescape(re.sub("<[^>]+>", "", m.group(2))), m.group(1)))
    return out


PR_ITEM = re.compile(
    r'\{"artist":"([^"]*)","data":\{[^}]*\},"id":"[^"]*","imageUrl":"[^"]*","startTime":"([^"]*)","trackTitle":"([^"]*)"'
)


def polskie_radio(url: str, collection: str):
    def f():
        s = get(url, timeout=30).replace('\\"', '"')
        i = s.find(f'"collectionName":"{collection}"')
        if i < 0:
            raise RuntimeError("brak sekcji playlisty")
        seg = s[i: i + 20000]
        out = []
        for artist, start, title in PR_ITEM.findall(seg):
            ts = start.replace("T", " ")[:19]
            out.append((json.loads(f'"{artist}"'), json.loads(f'"{title}"'), ts))
        return out
    return f


# slug (zgodny z scraper/odsluchane.py) -> funkcja bez argumentów
# zwraca (artist, title) lub (artist, title, start_ts "YYYY-MM-DD HH:MM:SS") albo None
FETCHERS: dict = {
    "rmf_fm": rmf("radio5"),
    "rmf_maxx": rmf("radio6"),
    "rmf_classic": rmf("radio7"),
    "radio_zet": eurozet("radiozet"),
    "chillizet": eurozet("zetchilli"),
    "meloradio": eurozet("zetgold"),
    "antyradio": eurozet("antyradio"),
    "eska": zpr(2380),
    "eska_rock": zpr(5380),
    "vox_fm": zpr(3980),
    "zlote_przeboje": tuba(9),
    "kiss_fm": tuba(8),  # do weryfikacji z odsluchane.eu
    "radio_plus": zpr(4990),
    "radio_357": r357,
    "nowy_swiat": nowy_swiat,
    "jedynka": polskie_radio("https://jedynka.polskieradio.pl/", "Jedynka - Playlista"),
    "trojka": polskie_radio("https://trojka.polskieradio.pl/", "Trójka - Playlista"),
}

# stacje odpytywane rzadziej (fetchery historii, ciężkie strony) — sekundy
INTERVALS = {"jedynka": 900, "trojka": 900, "nowy_swiat": 600}
