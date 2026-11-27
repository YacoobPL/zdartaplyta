"""Jedna piosenka = jeden identyfikator, choćby archiwum zapisało ją na kilka sposobów.

Archiwum nadaje osobne id różnym zapisom tego samego utworu, np.:
  „Lost Frequencies – Don't Forget (About Me)”, „… Don"T Forget …”, „… Dont Forget …”, „… Don`t Forget …”,
  „Bletka – Komu Miałabym Powiedzieć?” i „Bletka – Komu Mialabym Powiedziec”,
  „Kygo / Max McNown – Take Me Back” i „Kygo & Max Mcnown – Take Me Back”.
Gdyby liczyć je osobno, jedna piosenka grana 300 razy wyglądałaby jak dwie grane po 150, a przerwy między
emisjami wychodziłyby dwa razy dłuższe. `prepare()` porządkuje zapisy i scala takie warianty.

CO SCALAMY (ta sama piosenka):
  - zapisy różniące się tylko wielkością liter, interpunkcją, apostrofami, spacjami i znakami diakrytycznymi,
  - wykonawców zapisanych innymi separatorami („A / B”, „A & B”, „A Feat. B”), z pominiętym gościem,
    z odwróconą kolejnością („Bartosiewicz Edyta”), samym nazwiskiem („Wodecki”) albo literówką („Elly Oaks”),
  - remiksy, edycje i inne wersje tego samego utworu („(Kream Remix)”, „(Club Mix)”, „(Live)”, „(Acoustic)”,
    „(MTV Unplugged)”, „(2011)”): słuchacz słyszy wtedy tę samą piosenkę znowu,
  - tytuł z podtytułem w nawiasie i bez niego („Only Girl” i „Only Girl (In The World)”), jeśli jest tylko
    jeden taki podtytuł.
CZEGO NIE SCALAMY:
  - różnych części jednego utworu („Carmen (Uwertura)” i „Carmen (Pieśń Toreadora)”, „Peer Gynt (3)” i „(4)”),
  - tych samych tytułów różnych wykonawców (covery).

Dodatkowo `prepare()` usuwa wpisy, które nie są piosenkami (audycje, zapowiedzi, puste tytuły), i podwójne
wpisy archiwum: ta sama piosenka zapisana w tej samej stacji dwa razy w ciągu kilku minut.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from titles import Learned, fix, fix_artist, polish_sentence_case

CLASSICAL_STATION = "rmf_classic"

SPLIT = re.compile(r"\s*(?:/|&|,|\+|Λ|\bx\b|\bfeat\.?|\bft\.?|\boraz\b|\bi\b|\band\b|\bvs\.?|\bwith\b)\s*", re.I)
# dopisek oznaczający inną wersję tego samego utworu: przy porównaniu go pomijamy (remiks, live = ta sama piosenka)
VERSION_NOTE = re.compile(
    r"\b(?:remix|rmx|mix|edit|rework|re-?edit|bootleg|vip|dub|extended|club|sped up|slowed|flip|blend|mashup|"
    r"version|wersja|single|album|short|remaster\w*|live|na żywo|na zywo|acoustic|akustycznie|unplugged|"
    r"instrumental|demo|orchestral|symphonic|a cappella|acapella|session|sessions|scena zet|take \d+)\b|^\d{4}$",
    re.I)
# wpisy, które nie są piosenkami: audycje („Tiesto Radio Show”), zapowiedzi i komunikaty stacji
JUNK_TITLE = re.compile(r"\bradio show\b|www\.|repertuar|email protected|^g[łl]osowanie\b|^\d{4}-\d\d-\d\d", re.I)
JUNK_ARTIST = re.compile(r"dobre melo\b|^eska live remix$|^muzyka spod igły$|\bon air\b", re.I)
DOUBLE_ENTRY = timedelta(minutes=10)  # ta sama piosenka dwa razy w 10 minut to błąd zapisu, nie powtórka


def fold(s: str) -> str:
    """Małe litery bez znaków diakrytycznych, interpunkcji i spacji: „Don"T Forget!” -> „dontforget”."""
    s = unicodedata.normalize("NFKD", s.lower()).replace("ł", "l").replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "", "".join(ch for ch in s if not unicodedata.combining(ch)))


def _words(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).replace("ł", "l")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[a-z0-9]+", s.replace("-", "")))


def artist_set(artist: str) -> frozenset:
    """Wykonawcy jako zbiór osób; osoba = posortowane słowa („Bartosiewicz Edyta” = „Edyta Bartosiewicz”)."""
    parts = set()
    for p in SPLIT.split(artist):
        words = sorted(w for w in (fold(x) for x in re.split(r"[\s\-]+", re.sub(r"^the\s+", "", p.strip(), flags=re.I))) if w)
        if words:
            parts.add(" ".join(words))
    return frozenset(parts)


def _same_person(a: str, b: str) -> bool:
    if a == b:
        return True
    wa, wb = set(a.split()), set(b.split())
    if wa <= wb or wb <= wa:  # „Wodecki” i „Zbigniew Wodecki”, „Regard” i „DJ Regard”
        return True
    ca, cb = a.replace(" ", ""), b.replace(" ", "")
    return min(len(ca), len(cb)) >= 5 and SequenceMatcher(None, ca, cb).ratio() >= 0.8  # literówka


def bracket_key(inside: str) -> str:
    """Dopisek z nawiasu do porównań; wersje tego samego utworu („(X Remix)”, „(Live)”) dają pusty klucz."""
    if VERSION_NOTE.search(inside):
        return ""
    return re.sub(r"^the ", "", _words(inside))


def title_keys(title: str):
    """(tytuł bez nawiasów, zbiór dopisków z nawiasów) w postaci do porównań."""
    # „Tytuł - Live (Rock Jamboree '81)”, „Tytuł - Remastered 2011”: dopisek wersji po myślniku pomijamy jak nawias
    title = re.sub(r"\s[-–]\s(?:live|remaster|remix|acoustic|radio edit|single version|mono|stereo|demo)\b.*$",
                   "", title, flags=re.I)
    inner = re.findall(r"\(([^()]*)\)", title)
    base = fold(re.sub(r"\([^()]*\)", " ", title)) or fold(title)
    return base, frozenset(k for k in (bracket_key(x) for x in inner) if k)


def _accents(s: str) -> int:
    return sum(1 for ch in s if ord(ch) > 127 and ch.isalpha())


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def _similar_notes(a: frozenset, b: frozenset) -> bool:
    """Dopiski w nawiasach różnią się tylko literówką. Różne części utworu („(1)” i „(2)”, „Pierwszy Walc”
    i „Pierwszy Taniec”) nie są podobne: liczby muszą się zgadzać, a teksty pokrywać w co najmniej 85%."""
    if len(a) != len(b) or a == b:
        return False
    for x in a:
        if not any(re.findall(r"\d+", x) == re.findall(r"\d+", y) and len(x) >= 6
                   and SequenceMatcher(None, x, y).ratio() >= 0.85 for y in b):
            return False
    return True


# Zapisy tej samej piosenki, których reguły nie łapią (wykonawca, tytuł), w dowolnym zapisie.
# Dopisuj tu przypadki znalezione przy przeglądaniu danych.
MANUAL_SAME = [
    [("Robert Chojnacki & Andrzej Piaseczny", "Prawie Do Nieba"), ("Robert Chojnacki & Piasek", "Prawie Do Nieba")],
    [("Puff Daddy & Faith Evans", "I'll Be Missing You"), ("P. Diddy & Faith Evans", "I'll Be Missing You"),
     ("Diddy / Faith Evans", "I'll Be Missing You")],
    [("Edyta Górniak & Mieczyslaw Szczesniak", "Dumka Na Dwa Serca"),
     ("Edyta Górniak & Mietek Szcześniak", "Dumka Na Dwa Serca")],
    [("Shimza / Ar/Co / Kasango", "Fire Fire"), ("Shimza / Arco / Kasango", "Fire Fire")],
    [("Maanam", "Anioł (Młość To Wieczna Tęsknota)"), ("Maanam", "Aniol (Miłość To Wieczna Tesknota)")],
    [("Ely Oaks / Lavinia", "Reasons"), ("Elly Oaks / Lavinia", "Reasons")],
    [("Alonr", "Back To Yours"), ("Alorn", "Back To Yours")],
    [("Roksana Węgiel", "Miasto"), ("Roxie Węgiel", "Miasto")],
    [("Kesha", "Tik Tok"), ("Ke$Ha", "Tik Tok")],
    [("Vixen", "Ne Rozumiju"), ("Vix.n", "Ne Rozumiju")],
    [("Malcolm McLaren & Catherine Deneuve", "Paris, Paris"), ("Malcolm MC Laren", "Paris Paris")],
    [("Dakha Brakha", "Ptakh"), ("Dakhabrakha", "Ptakh")],
    [("Alex C & Y-Ass", "Du Hast Den Schönsten Arsch Der Welt"), ("Alex C. / Yass", "Du Hast Den Schönsten Arsch Der Welt")],
    [("Gaba Kościug / Dawid Płonka", "Kłódki"), ("Ggluv / Dawid Płonka", "Kłódki")],
]

# Archiwum dzieli wpis „Wykonawca - Tytuł” na pierwszym „ - ”, więc „Rihanna & Jay - Z - Umbrella” daje wykonawcę
# „Rihanna & Jay” i tytuł „Z - Umbrella”. Sklejamy z powrotem nazwy z myślnikiem: te z listy i te, które gdzie indziej
# w danych występują jako cały wykonawca („O-Zone”). Prawdziwe tytuły z myślnikiem („E.T. - Main Title”) zostają.
HYPHEN_NAMES = {"jay-z", "o-zone", "in-grid", "alt-j", "taylor-joy", "ryder-jones", "scott-heron", "del-tones",
                "career-cast", "ne-yo", "t-pain", "a-ha"}


def _rejoin_hyphen(raw_rows):
    known = set(HYPHEN_NAMES)
    for _, _, _, a, _ in raw_rows:
        for w in a.lower().split():
            if "-" in w:
                known.add(w)
    cache = {}
    out = []
    for st, ts, sid, a, t in raw_rows:
        k = (a, t)
        if k not in cache:
            cache[k] = k
            m = re.match(r"^(\S{1,6}) - (.+)$", t)
            if m and a.split():
                joined = f"{a.split()[-1]}-{m.group(1)}".lower()
                if joined in known:
                    cache[k] = (f"{a}-{m.group(1)}", m.group(2))
        out.append((st, ts, sid, *cache[k]))
    return out


def _same_artist(a: frozenset, b: frozenset) -> bool:
    """Ci sami wykonawcy, choćby jednego z gości pominięto: każda osoba z krótszej listy jest na dłuższej."""
    if not a or not b:
        return False
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    return all(any(_same_person(x, y) for y in big) for x in small)


def _apostrophe(s: str) -> bool:
    return "'" in s


def canonical(rows):
    """rows: (stacja, ts, id, wykonawca, tytuł) po czyszczeniu. Zwraca (id -> id wspólne, id -> (wykonawca, tytuł))."""
    variants = defaultdict(Counter)  # id -> zapisy z liczbą emisji
    for r in rows:
        variants[r[2]][(r[3], r[4])] += 1
    plays = {sid: sum(c.values()) for sid, c in variants.items()}
    main = {sid: c.most_common(1)[0][0] for sid, c in variants.items()}
    info = {sid: (title_keys(t), artist_set(a)) for sid, (a, t) in main.items()}
    uf = _UF()

    # 1. ten sam tytuł (z dopiskami) i ci sami wykonawcy, choćby z pominiętym gościem
    by_title = defaultdict(list)
    for sid, ((base, br), _) in info.items():
        by_title[(base, br)].append(sid)
    for sids in by_title.values():
        for i, a in enumerate(sids):
            for b in sids[i + 1:]:
                if _same_artist(info[a][1], info[b][1]):
                    uf.union(a, b)

    # 2. podtytuł w nawiasie: w obrębie tego samego tytułu i tych samych wykonawców
    by_base = defaultdict(list)
    for sid, ((base, _), _) in info.items():
        by_base[base].append(sid)
    for sids in by_base.values():
        if len(sids) < 2:
            continue
        # grupy wykonawców, którzy mają kogoś wspólnego (covery innych wykonawców zostają osobno)
        auf = _UF()
        for i, a in enumerate(sids):
            for b in sids[i + 1:]:
                if _same_artist(info[a][1], info[b][1]):
                    auf.union(a, b)
        comps = defaultdict(list)
        for s in sids:
            comps[auf.find(s)].append(s)
        for comp in comps.values():
            # podtytuły różniące się literówką („Man In Motion” i „Main In Motion”) to ten sam podtytuł
            subtitled = [s for s in comp if info[s][0][1]]
            for i, a in enumerate(subtitled):
                for b in subtitled[i + 1:]:
                    if _similar_notes(info[a][0][1], info[b][0][1]):
                        uf.union(a, b)
            plain = [s for s in comp if not info[s][0][1]]
            if plain and subtitled and len({uf.find(s) for s in subtitled}) == 1:
                for s in plain + subtitled:
                    uf.union(plain[0], s)

    # 3. tytuły ucięte przez archiwum na 50 znakach: początek pełnego tytułu tego samego wykonawcy
    by_artist = defaultdict(list)
    for sid, (a, t) in main.items():
        by_artist[artist_set(a)].append(sid)
    for sids in by_artist.values():
        if len(sids) < 2:
            continue
        full = {s: fold(main[s][1]) for s in sids}
        for s in sids:
            if len(main[s][1]) >= 45:
                for o in sids:
                    if o != s and len(full[o]) > len(full[s]) >= 30 and full[o].startswith(full[s]):
                        uf.union(o, s)
                        break

    # 4. ręcznie wskazane pary, których reguły nie łapią (zob. MANUAL_SAME)
    by_key = defaultdict(list)
    for sid, (a, t) in main.items():
        by_key[(fold(a), fold(t))].append(sid)
    for group in MANUAL_SAME:
        sids = [s for a, t in group for s in by_key.get((fold(a), fold(t)), [])]
        for s in sids[1:]:
            uf.union(sids[0], s)

    clusters = defaultdict(list)
    for sid in variants:
        clusters[uf.find(sid)].append(sid)
    # ile różnych piosenek ma wykonawca zapisany dokładnie tak: poprawna pisownia zwykle powtarza się
    # przy wielu piosenkach, literówka („Greata Van Fleet”, „Trogss”) przy jednej
    songs_of = defaultdict(set)
    for sid, (a, t) in main.items():
        songs_of[a].add(fold(t))
    canon, shown = {}, {}
    for members in clusters.values():
        head = max(members, key=lambda s: plays[s])
        allv = Counter()
        for s in members:
            allv.update(variants[s])
        (artist, title), _ = allv.most_common(1)[0]
        # zgubione znaki diakrytyczne: jeśli inny zapis tego samego tytułu ma je, pokazujemy właśnie jego
        same_t = Counter()
        same_a = Counter()
        for (a, t), n in allv.items():
            if fold(t) == fold(title):
                same_t[t] += n
            if fold(a) == fold(artist):
                same_a[a] += n
        # zapis z polskimi znakami i z apostrofem („Don't”, „Summer Of '69”) wygrywa z zapisem bez nich
        title = max(same_t, key=lambda t: (_accents(t) > 0, _apostrophe(t), same_t[t]))
        artist = max(same_a, key=lambda a: (_accents(a) > 0, _apostrophe(a), same_a[a]))
        if len(artist_set(artist)) == 1:
            # jeden wykonawca zapisany różnie („Miley” i „Miley Cyrus”, literówki): pisownia z większą liczbą piosenek
            solo = Counter()
            for (a, _), n in allv.items():
                if len(artist_set(a)) == 1:
                    solo[a] += n
            best = max(solo, key=lambda a: (len(songs_of[a]), solo[a]))
            if len(songs_of[best]) > len(songs_of[artist]):
                artist = best
        for s in members:
            canon[s] = head
        shown[head] = (artist, title)
    return canon, shown


def prepare(raw_rows):
    """Z wierszy bazy (stacja, ts, id, wykonawca, tytuł) robi wiersze gotowe do liczenia:
    poprawiony zapis, jedno id na piosenkę, bez wpisów niebędących piosenkami i bez podwójnych wpisów.
    Kolejność: wg stacji i czasu."""
    cache = {}

    def clean(a, t):
        k = (a, t)
        if k not in cache:
            a2, t2 = fix_artist(a), fix(t, sentence=False)
            if len(a2) > len(t2) + 2 and a2.lower().endswith(" " + t2.lower()):
                a2 = a2[: -len(t2) - 1]  # „Joni Mitchell The Circle Game – The Circle Game”
            cache[k] = (a2, t2)
        return cache[k]

    rows = [(st, ts, sid, *clean(a, t)) for st, ts, sid, a, t in _rejoin_hyphen(raw_rows)]
    rows = [r for r in rows if r[4].strip() and r[3].strip() and not JUNK_TITLE.search(r[4])
            and not JUNK_ARTIST.search(r[3])]
    learned = Learned(Counter((r[3], r[4]) for r in rows))
    # muzyka klasyczna i filmowa: wykonawcy grani głównie w RMF Classic. Ich tytuły zostają bez zapisu
    # zdaniowego, bo pełno w nich nazw własnych („Walc (Trędowata)”, „Peer Gynt”, „Cyrulik Sewilski”)
    by_artist = defaultdict(Counter)
    for r in rows:
        by_artist[r[3]][r[0] == CLASSICAL_STATION] += 1
    classical = {a for a, c in by_artist.items() if c[True] >= c[False]}
    lcache = {}

    def learn(a, t):
        k = (a, t)
        if k not in lcache:
            t2 = learned.title(t)
            lcache[k] = (learned.artist(a), t2 if a in classical else polish_sentence_case(t2))
        return lcache[k]

    rows = [(st, ts, sid, *learn(a, t)) for st, ts, sid, a, t in rows]
    canon, shown = canonical(rows)
    rows = sorted(((st, ts, canon[sid], *shown[canon[sid]]) for st, ts, sid, _, _ in rows), key=lambda r: (r[0], r[1]))
    out, last = [], {}
    for r in rows:
        t = datetime.fromisoformat(r[1])
        k = (r[0], r[2])
        if k in last and t - last[k] < DOUBLE_ENTRY:
            continue  # ta sama piosenka zapisana drugi raz w ciągu kilku minut
        last[k] = t
        out.append(r)
    return out
