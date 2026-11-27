"""Dodatkowe zestawienia do strony: licznik świąteczny, wspólne piosenki między stacjami,
polskie piosenki w dzień i w nocy (szacunek) oraz trafność przewidywań.

Każda funkcja dostaje listę emisji `rows`: (stacja, "RRRR-MM-DD GG:MM", id_utworu, wykonawca, tytuł).
"""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta

SPLIT = re.compile(r"\s*(?:/|&|,|\+|\bx\b|\bfeat\.?|\bft\.?|\boraz\b|\bi\b)\s*")
BRACKETS = re.compile(r"\s*[\(\[].*?[\)\]]")


def artist_parts(artist: str) -> list[str]:
    return [x.strip() for x in SPLIT.split(artist.lower()) if x.strip()]


def same_recording_key(artist: str, title: str):
    """Ten sam utwór zapisany w archiwum na różne sposoby: „A / B”, „A & B”, „A, B”, „A Feat. B”, inna wielkość liter.

    Dopisków w nawiasach NIE usuwamy: to, co po czyszczeniu tytułów zostało w nawiasie, odróżnia nagrania
    („(Kream Remix)”, „(Live)”) albo wręcz różne utwory („Carmen (Uwertura)” i „Carmen (Pieśń Toreadora)”,
    „Walc (Ziemia Obiecana)” i „Walc (Trędowata)”).
    """
    return (" ".join(title.lower().split()), frozenset(artist_parts(artist)))


def canonical_ids(rows) -> dict:
    """Mapuje każde id piosenki z archiwum na jedno id dla wszystkich jej zapisów (najczęściej granego wariantu)."""
    plays = defaultdict(Counter)
    for r in rows:
        plays[same_recording_key(r[3], r[4])][r[2]] += 1
    out = {}
    for c in plays.values():
        best = c.most_common(1)[0][0]
        for sid in c:
            out[sid] = best
    return out


def song_key(artist: str, title: str):
    """Ta sama piosenka bywa zapisana różnie („A / B”, „A & B”, z dopiskiem w nawiasie)."""
    return (BRACKETS.sub("", title.lower()).strip(), frozenset(artist_parts(artist)))


# ------------------------------------------------------------------ licznik świąteczny
# Pełne tytuły (małymi literami, bez dopisków w nawiasach), które nie zawierają żadnego ze słów-kluczy poniżej.
XMAS_TITLES = {
    # --- angielskie
    "let it snow", "let it snow! let it snow! let it snow!", "winter wonderland", "sleigh ride", "santa baby",
    "santa tell me", "underneath the tree", "one more sleep", "fairytale of new york", "wonderful christmastime",
    "silent night", "o holy night", "oh holy night", "deck the halls", "o come all ye faithful", "o come, all ye faithful",
    "hark! the herald angels sing", "hark the herald angels sing", "god rest ye merry gentlemen", "away in a manger",
    "the little drummer boy", "little drummer boy", "mary's boy child", "mary's boy child / oh my lord",
    "frosty the snowman", "here comes santa claus", "run rudolph run", "run run rudolph", "up on the housetop",
    "silver bells", "carol of the bells", "do you hear what i hear", "do you hear what i hear?", "what child is this",
    "what child is this?", "angels we have heard on high", "baby it's cold outside", "baby, it's cold outside",
    "stop the cavalry", "walking in the air", "a spaceman came travelling", "when a child is born", "saviour's day",
    "candy cane lane", "santa's coming for us", "ho ho ho", "man with the bag", "wrapped in red", "little saint nick",
    "mele kalikimaka", "santa, can't you hear me", "santa can't you hear me", "dear santa", "santa claus lane",
    "happy holiday", "happy holidays", "it's the most wonderful time of the year", "the most wonderful time of the year",
    "december song", "something about december", "winter things", "naughty list", "in dulci jubilo",
    "o little town of bethlehem",
    # --- polskie piosenki świąteczne i zimowe
    "dzień jeden w roku", "dzien jeden w roku", "pada śnieg", "pada snieg",
    "z kopyta kulig rwie", "przekażmy sobie znak pokoju", "przekazmy sobie znak pokoju", "mario czy już wiesz",
    "mario, czy już wiesz", "mario czy juz wiesz", "na całej połaci śnieg", "na calej polaci snieg", "skrzypi wóz",
    "świeć gwiazdeczko", "świeć, gwiazdeczko, świeć", "świeć gwiazdeczko świeć", "hej ludzie idą święta",
    # --- polskie kolędy i pastorałki
    "cicha noc", "lulajże jezuniu", "lulajze jezuniu", "wśród nocnej ciszy", "wsrod nocnej ciszy", "gdy śliczna panna",
    "bóg się rodzi", "bog sie rodzi", "gdy się chrystus rodzi", "pójdźmy wszyscy do stajenki", "jezus malusieńki",
    "mizerna cicha", "anioł pasterzom mówił", "do szopy hej pasterze", "do szopy, hej pasterze", "oj maluśki maluśki",
    "oj maluśki, maluśki", "w żłobie leży", "tryumfy króla niebieskiego", "nie było miejsca dla ciebie", "mędrcy świata",
    "mędrcy świata, monarchowie", "z narodzenia pana", "hej w dzień narodzenia", "gore gwiazda jezusowi",
    "północ już była", "a wczora z wieczora", "bracia patrzcie jeno", "jakaś światłość", "dnia jednego o północy",
    "nowy rok bieży", "przybieżeli do betlejem",
    # --- niemieckie
    "stille nacht", "stille nacht, heilige nacht", "o tannenbaum", "leise rieselt der schnee", "kling glöckchen",
    "kling, glöckchen, klingelingeling", "ihr kinderlein kommet", "o du fröhliche", "alle jahre wieder",
    "süßer die glocken nie klingen", "es ist ein ros entsprungen", "morgen kommt der weihnachtsmann",
    # --- hiszpańskie
    "noche de paz", "los peces en el río", "los peces en el rio", "mi burrito sabanero", "campana sobre campana",
    "el tamborilero", "arre borriquito", "el burrito de belén",
    # --- włoskie, francuskie, łacińskie i inne
    "tu scendi dalle stelle", "astro del ciel", "vive le vent", "douce nuit", "douce nuit, sainte nuit",
    "il est né le divin enfant", "mon beau sapin", "minuit, chrétiens", "adeste fideles", "gloria in excelsis deo",
    "shchedryk", "щедрик",
}
# Tytuły, które noszą też zwykłe piosenki: liczymy je tylko z właściwym wykonawcą.
XMAS_NEED_ARTIST = {
    "snowman": ("sia",), "kto wie": ("de su",), "2000 miles": ("pretenders",), "stay another day": ("east 17",),
    "my only wish": ("britney",), "wonderful dream": ("thornton",), "joy to the world": ("carey", "pentatonix", "houston"),
    "jest taki dzień": ("czerwone gitary", "krajewski"), "jest taki dzien": ("czerwone gitary", "krajewski"),
}
# Tytuły ze słowem-kluczem, które piosenkami świątecznymi nie są.
XMAS_NOT = {"merry christmas mr. lawrence", "merry christmas, mr. lawrence", "merry christmas mr lawrence"}
# Słowa i zwroty, które w tytule praktycznie zawsze oznaczają piosenkę świąteczną (w kilku językach).
XMAS_WORDS = re.compile(
    r"christmas|\bx-?mas\b|navidad|weihnacht|\bnatale\b|\bno[eë]l\b|"
    r"santa claus|rudolph|reindeer|mistletoe|jingle bell|holidays are coming|"
    r"kolęd|\bkoled[aęyo]\b|pastorałk|pastoralk|betlejem|wigili|"
    r"świąteczn|swiateczn|\bświąt\b|bożonarodz|bo[żz]e narodzenie|bo[żz]ego narodzenia|choink|"
    r"święty mikołaj|swiety mikolaj|"
    r"(?:idą|bliżej|już|na|w|te|nasze|białe|magiczne|wesołe) święta|święta[, ]+święta|święta (?:bez|z|to|idą|tuż)|"
    r"(?:ida|blizej) swieta|weso[łl]ych [śs]wi[ąa]t",
    re.I,
)


VERSION_NOTE = re.compile(r"[\(\[][^\)\]]*\b(?:version|remix|mix|edit)\b[^\)\]]*[\)\]]", re.I)


def is_xmas(artist: str, title: str) -> bool:
    t = BRACKETS.sub("", title.lower()).strip()
    if t in XMAS_NOT:
        return False
    if t in XMAS_NEED_ARTIST:
        return any(x in artist.lower() for x in XMAS_NEED_ARTIST[t])
    # dopisek o wersji („Mistletoe Version”, „Christmas Remix”) przy zwykłej piosence nie robi z niej świątecznej
    plain = VERSION_NOTE.sub("", title)
    return t in XMAS_TITLES or bool(XMAS_WORDS.search(plain))


def xmas_season_start(today: datetime):
    """Początek sezonu: 1 października. Poza sezonem (7 stycznia – 30 września) zwraca None.

    Nie 1 listopada: „Last Christmas” potrafi polecieć już w październiku (w 2026 r. – 31 października).
    """
    if today.month >= 10:
        return datetime(today.year, 10, 1)
    if today.month == 1 and today.day <= 6:
        return datetime(today.year - 1, 10, 1)
    return None


def xmas(rows, today: datetime, data_start: str | None = None):
    """Piosenki świąteczne w bieżącym sezonie. `data_start` to pierwszy dzień, z którego mamy dane:
    jeśli jest późniejszy niż początek sezonu, liczymy od niego i mówimy o tym na stronie."""
    since = xmas_season_start(today)
    if since is None:
        return None
    limited = bool(data_start and data_start[:10] > since.date().isoformat())
    if limited:
        since = datetime.fromisoformat(data_start[:10])
    s0 = since.isoformat(sep=" ")
    hits = [r for r in rows if r[1] >= s0 and is_xmas(r[3], r[4])]
    hits.sort(key=lambda r: r[1])
    by_song, by_station = defaultdict(list), defaultdict(list)
    for r in hits:
        by_song[song_key(r[3], r[4])].append(r)
        by_station[r[0]].append(r)
    lc = [r for r in hits if BRACKETS.sub("", r[4].lower()).strip() == "last christmas" and "wham" in r[3].lower()]
    return {
        "since": since.date().isoformat(),
        "since_is_data_start": limited,
        "total": len(hits),
        "songs": sorted(({"artist": v[0][3], "title": v[0][4], "plays": len(v), "stations": len({x[0] for x in v}),
                          "first_ts": v[0][1][:16], "first_station": v[0][0]} for v in by_song.values()),
                        key=lambda x: -x["plays"])[:10],
        "last_christmas": {"plays": len(lc), "first_ts": lc[0][1][:16] if lc else None, "first_station": lc[0][0] if lc else None,
                           "by_station": dict(Counter(r[0] for r in lc).most_common())},
        "stations": {st: {"plays": len(v), "first_ts": v[0][1][:16], "first_title": v[0][4], "first_artist": v[0][3]}
                     for st, v in by_station.items()},
    }


# ------------------------------------------------------------------ na co przełączyć
def switch(rows, min_plays: int = 4):
    """Dla stacji A: jaka część tego, co leci w stacji B, to piosenki znane z A.

    „Znana z A” = A zagrała ją co najmniej `min_plays` razy w badanym okresie (mniej więcej raz w tygodniu).
    Liczymy udział w zagraniach B, a nie w liście tytułów, bo to słyszy ktoś, kto przełączy stację.
    """
    cnt = defaultdict(Counter)
    for st, _, _, a, t in rows:
        cnt[st][song_key(a, t)] += 1
    known = {st: {k for k, n in c.items() if n >= min_plays} for st, c in cnt.items()}
    out = {}
    for a in cnt:
        res = []
        for b in cnt:
            if a == b:
                continue
            total = sum(cnt[b].values())
            same = sum(n for k, n in cnt[b].items() if k in known[a])
            res.append({"k": b, "pct": round(100 * same / total, 1) if total else 0})
        out[a] = sorted(res, key=lambda x: x["pct"])
    return out


# ------------------------------------------------------------------ polskie piosenki (szacunek)
PL_CHARS = re.compile(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")
FOREIGN_CHARS = re.compile(r"[àáâãäåæçèéêëìíîïñòôõöøùúûüýÿß]", re.I)
# słowa, które w tytule piosenki praktycznie oznaczają język polski (bez dwuznacznych: „to”, „na”, „my”, „pan”, „sam”…)
PL_WORDS = {
    "nie", "jest", "jak", "mnie", "ciebie", "tobie", "kocham", "kochaj", "moje", "moja", "twoje", "twoja", "nasz", "nasza",
    "dla", "tylko", "jeszcze", "zawsze", "nigdy", "kiedy", "gdzie", "wszystko", "nic", "noc", "nocy", "serce", "lato",
    "czas", "bez", "przez", "przed", "jestem", "razem", "dobrze", "dziewczyna", "niebo", "morze", "wiatr", "deszcz",
    "marzenia", "droga", "miasto", "jutro", "wczoraj", "teraz", "bardzo", "oczy", "rano", "kwiat", "gwiazda", "czy",
    "albo", "gdy", "sezon", "cicho", "ona", "oni", "koniec", "obok", "czego", "wszyscy", "nikt", "raz", "pierwszy",
    "ostatni", "ostatnia", "nowy", "nowa", "stary", "wielki", "polska", "polski", "warszawa", "warszawy", "zima",
    "wiosna", "wakacje", "sny", "dusza", "krew", "wojna", "przyjaciel", "brat", "siostra", "ojciec", "matka", "kto",
    "dlaczego", "samotny", "samotna", "smutek", "strach", "nadzieja", "wiara", "prawda", "zdrada", "daj", "czekaj",
    "czekam", "wiem", "wiesz", "umiem", "masz", "mamy", "lubisz", "ty", "ja", "jej", "jego", "nas", "was", "nam",
    "tak", "ale", "lecz", "bo", "aby", "niech", "chodz", "zostan", "powiedz", "zabierz", "piosenka", "taniec",
    "kochanie", "kochana", "kochany", "skarbie", "maly", "mala", "wolny", "wolna", "dom", "domu", "ulica", "okno",
}


def is_pl_title(title: str) -> bool:
    if PL_CHARS.search(title):
        return True
    if FOREIGN_CHARS.search(title):
        return False
    words = re.findall(r"[^\W\d_]+", BRACKETS.sub("", title.lower()))
    hits = [w for w in words if w in PL_WORDS]
    # jedno krótkie słowo to za mało („Ale”, „Raz”, „Dom” bywają też obce); wystarczą dwa albo jedno dłuższe
    return len(hits) >= 2 or any(len(w) >= 5 for w in hits)


def polish(rows):
    """Udział polskich piosenek w dzień (5:00–24:00) i w nocy (0:00–5:00) – SZACUNEK.

    Języka nie znamy, więc zgadujemy: piosenka jest „polska”, jeśli ma polski tytuł albo jej wykonawca
    ma w naszych danych inne piosenki z polskimi tytułami. Polscy wykonawcy śpiewający po angielsku
    zostaną policzeni jako polscy, a polska piosenka nieznanego nam wykonawcy z obcym tytułem – nie.
    Ten sam błąd dotyczy dnia i nocy, więc porównanie dzień/noc jest pewniejsze niż same procenty.
    """
    songs = {}
    for _, _, _, a, t in rows:
        songs.setdefault(song_key(a, t), (a, t))
    title_pl = {k: is_pl_title(t) for k, (a, t) in songs.items()}
    per_artist = defaultdict(lambda: [0, 0])  # [piosenek z polskim tytułem, wszystkich]
    for k, (a, t) in songs.items():
        for p in artist_parts(a):
            per_artist[p][1] += 1
            per_artist[p][0] += title_pl[k]
    pl_artist = {p for p, (pl, n) in per_artist.items() if pl >= 2 or (pl >= 1 and pl / n >= 0.5)}
    song_pl = {k: title_pl[k] or any(p in pl_artist for p in artist_parts(a)) for k, (a, t) in songs.items()}
    agg = defaultdict(lambda: {"day": [0, 0], "night": [0, 0], "by_title": 0})
    for st, ts, _, a, t in rows:
        k = song_key(a, t)
        part = "night" if int(ts[11:13]) < 5 else "day"
        agg[st][part][1] += 1
        agg[st][part][0] += song_pl[k]
        agg[st]["by_title"] += title_pl[k]
    out = {}
    for st, v in agg.items():
        d, n = v["day"], v["night"]
        pl_all = d[0] + n[0]
        out[st] = {
            "day": round(100 * d[0] / d[1]) if d[1] else None,
            "night": round(100 * n[0] / n[1]) if n[1] else None,
            "all": round(100 * pl_all / (d[1] + n[1])) if d[1] + n[1] else None,
            "n_night": n[1],
            # ile „polskich” zagrań rozpoznaliśmy po samym tytule (reszta po wykonawcy) – miara pewności
            "by_title": round(100 * v["by_title"] / pl_all) if pl_all else None,
        }
    return out


# ------------------------------------------------------------------ trafność przewidywań
def prediction_accuracy(rows, end: datetime, test_days: int = 7):
    """Sprawdza przewidywania na danych, których nie widziały: odstępy liczone z wcześniejszych dni,
    test na ostatnich `test_days` pełnych dobach. Te same reguły co na stronie (odstęp do 8 h, mały rozrzut)."""
    cut = end - timedelta(days=test_days)
    per = defaultdict(lambda: defaultdict(list))
    for st, ts, sid, _, _ in rows:
        per[st][sid].append(datetime.fromisoformat(ts))
    out = {}
    for st, songs in per.items():
        n = hits = 0
        errs = []
        for times in songs.values():
            times.sort()
            train = [t for t in times if t < cut]
            test = [t for t in times if t >= cut]
            if len(train) < 8 or len(test) < 2:
                continue
            gaps = sorted((b - a).total_seconds() / 3600 for a, b in zip(train, train[1:]))
            g, q1, q3 = statistics.median(gaps), gaps[len(gaps) // 4], gaps[(3 * len(gaps)) // 4]
            if g > 8 or (q3 - q1) > 0.9 * g:
                continue
            for a, b in zip(test, test[1:]):
                real = (b - a).total_seconds() / 3600
                n += 1
                hits += q1 <= real <= q3
                errs.append(abs(real - g) * 60)
        if n >= 20:
            out[st] = {"n": n, "hit": round(100 * hits / n), "err_min": round(statistics.median(errs))}
    return out
