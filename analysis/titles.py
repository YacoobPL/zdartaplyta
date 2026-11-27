"""Poprawki zapisu tytułów i wykonawców ze źródeł, które gubią polskie znaki.

Działa tylko na polu, które NIE ma żadnej polskiej litery i zawiera co najmniej jedno
rozpoznane słowo ze słownika. Poprawnie zapisane tytuły zostają nietknięte.
"""
from __future__ import annotations

import re
import unicodedata

from title_notes import strip_notes

PL = re.compile(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")

# słowa jednoznaczne (bez polskich znaków nie istnieją albo prawie zawsze są błędem)
WORDS = {
    "sie": "się", "zycia": "życia", "zycie": "życie", "zyciu": "życiu", "milosc": "miłość", "wolnosc": "wolność",
    "jestes": "jesteś", "moze": "może", "byc": "być", "sa": "są", "tez": "też", "juz": "już", "zagiel": "żagiel",
    "slodkiego": "słodkiego", "milego": "miłego", "polske": "polskę", "wehikul": "wehikuł", "swiat": "świat",
    "ksiezycowa": "księżycowa", "mna": "mną", "moj": "mój", "kawalek": "kawałek", "podlogi": "podłogi", "soba": "sobą",
    "obudz": "obudź", "mowie": "mówię", "miec": "mieć", "trwac": "trwać", "swiatloczula": "światłoczuła",
    "miales": "miałeś", "spelni": "spełni", "znow": "znów", "sluga": "sługa", "dzis": "dziś", "smiac": "śmiać",
    "sprzedaz": "sprzedaż", "kiedys": "kiedyś", "cie": "cię", "znajde": "znajdę", "stalo": "stało", "zeba": "zęba",
    "cale": "całe", "zlo": "zło", "ogien": "ogień", "pelne": "pełne", "zdarzyc": "zdarzyć", "zastanow": "zastanów",
    "caly": "cały", "zgielk": "zgiełk", "lubie": "lubię", "nia": "nią", "mala": "mała", "roz": "róż", "cegla": "cegła",
    "chodz": "chodź", "krolowie": "królowie", "blizej": "bliżej", "wieksza": "większa", "niz": "niż",
    "bedzie": "będzie", "wiecznosc": "wieczność", "konczy": "kończy", "starac": "starać", "cos": "coś",
    "kazdy": "każdy", "usmiech": "uśmiech", "twoj": "twój", "gorace": "gorące", "ciesze": "cieszę",
    "naprawde": "naprawdę", "przyznac": "przyznać", "chcialbym": "chciałbym", "toba": "tobą", "podzialy": "podziały",
    "cala": "cała", "gdzies": "gdzieś", "byl": "był", "runal": "runął", "plaz": "plaż", "wybacze": "wybaczę",
    "pozno": "późno", "zakochalem": "zakochałem", "budzcie": "budźcie", "marzen": "marzeń",
    "przepieknie": "przepięknie", "wiem": "wiem", "szczescie": "szczęście", "lzy": "łzy", "zolta": "żółta",
    "piesn": "pieśń", "ktorej": "której", "ktory": "który", "ktora": "która", "wszedzie": "wszędzie",
    "dziekuje": "dziękuję", "przyjdz": "przyjdź", "badz": "bądź", "zabierz": "zabierz", "mlodosc": "młodość",
    "slonce": "słońce", "noca": "nocą", "zlote": "złote", "zloty": "złoty", "dluga": "długa", "dlugo": "długo",
    "rece": "ręce", "reke": "rękę", "glowa": "głowa", "glowe": "głowę", "wlasnie": "właśnie", "zostan": "zostań",
    "odejdz": "odejdź", "spojrz": "spójrz", "powiedz": "powiedz", "pamietam": "pamiętam", "pamietasz": "pamiętasz",
    "swiatla": "światła", "swiatlo": "światło", "swiecie": "świecie", "ksiezyc": "księżyc", "milosci": "miłości",
    "zyczen": "życzeń", "skora": "skóra", "latwopalni": "łatwopalni",
    "teskno": "tęskno", "tesknie": "tęsknię", "sen": "sen", "ze": "ze",
    # nazwy własne
    "dzem": "Dżem", "chlopcy": "Chłopcy", "oddzial": "Oddział", "zamkniety": "Zamknięty", "czeslaw": "Czesław",
    "dabrowska": "Dąbrowska", "lipinski": "Lipiński", "gawlinski": "Gawliński", "gassowski": "Gąssowski",
    "podsiadlo": "Podsiadło", "zawialow": "Zawiałow", "mily": "Miły", "snieg": "Śnieg", "krolowa": "królowa",
}
# słowa, które same w sobie nie wystarczą, żeby uznać pole za polskie (poprawne także bez znaków)
NEUTRAL = {"wiem", "sen", "ze", "powiedz", "zabierz"}

EXACT = {  # pełne pola wymagające ręcznej poprawki
    "Kuba I Kuba": "Kuba i Kuba",
    "Obywatel G.c.": "Obywatel G.C.",
    "T.love": "T.Love",
    "O.n.a": "O.N.A.",
    "Miu & Zalia": "Miü & Zalia",
    # wykonawcy, których nazwa składa się ze zwykłych słów
    "Lzy": "Łzy",
    "Mala Orkiestra Dancingowa": "Mała Orkiestra Dancingowa",
    "Juz Nie Zyjesz": "Już Nie Żyjesz",
    "Czeslaw Spiewa": "Czesław Śpiewa",
}

# krótkie słowa, które istnieją też w innych językach („Sie” po niemiecku, „Sa” po włosku, „Mala” po hiszpańsku)
AMBIGUOUS = {"sa", "sie", "cos", "mala", "cale", "cala", "nia"}
# słowa zdradzające obcy tytuł; wystarczą do rozstrzygnięcia, gdy jedyne trafienia są dwuznaczne
FOREIGN = {"the", "and", "of", "in", "de", "che", "non", "un", "la", "le", "el", "il", "der", "die", "das", "und",
           "you", "my", "love", "feat", "ti", "amo", "du", "ich", "je", "tu", "es", "que", "no"}
# litery z akcentami spoza polskiego alfabetu: pole jest wtedy na pewno obce
OTHER_ACCENTS = re.compile(r"[àáâãäåæçèéêëìíîïñòôõöøùúûüýÿßÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÔÕÖØÙÚÛÜÝ]")

TOKEN = re.compile(r"[^\W\d_]+")  # całe słowa, także z obcymi akcentami (nie tniemy „Luísa” na „Lu” i „sa”)


def _case(src: str, dst: str) -> str:
    if dst[0].isupper():  # nazwa własna
        return dst
    if src.isupper() and len(src) > 1:
        return dst.upper()
    if src[0].isupper():
        return dst[0].upper() + dst[1:]
    return dst




def _nfc(s: str) -> str:
    # część źródeł zapisuje „ś” jako „s” + osobny znak akcentu; sklejamy to w jedną literę
    return unicodedata.normalize("NFC", s)


def fix(s: str) -> str:
    """Tytuł utworu: dopisuje polskie znaki, jeśli pole wygląda na polskie."""
    if not s:
        return s
    s = _nfc(s)
    s = strip_notes(s)  # bez „(Feat. X)”, „(Radio Edit)”, „[From …]” itp.
    if s in EXACT:
        return EXACT[s]
    if PL.search(s) or OTHER_ACCENTS.search(s):
        return s
    tokens = [w.lower() for w in TOKEN.findall(s)]
    hits = [w for w in tokens if w in WORDS and w not in NEUTRAL]
    if not hits:
        return s
    if all(h in AMBIGUOUS for h in hits) and (len(tokens) == 1 or any(w in FOREIGN for w in tokens)):
        return s  # „Mala”, „Alles Erzählte Sie”, „Non Sa Dire Addio”
    out = TOKEN.sub(lambda m: _case(m.group(0), WORDS[m.group(0).lower()]) if m.group(0).lower() in WORDS else m.group(0), s)
    # w polskim tytule spójnik „I” zapisujemy małą literą (nie na początku)
    out = re.sub(r"(?<=\S) I (?=\S)", " i ", out)
    return out


def fix_artist(s: str) -> str:
    """Wykonawca: tylko nazwy własne ze słownika („Dzem” -> „Dżem”). Zwykłych słów nie ruszamy,
    bo psuły obce nazwy („Nia Smith” -> „Nią Smith”, „John Cale” -> „John Całe”)."""
    if not s:
        return s
    s = _nfc(s)
    if s in EXACT:
        return EXACT[s]
    if PL.search(s) or OTHER_ACCENTS.search(s):
        return s
    proper = lambda w: w.lower() in WORDS and WORDS[w.lower()][0].isupper()  # noqa: E731
    if not any(proper(w) for w in TOKEN.findall(s)):
        return s
    out = TOKEN.sub(lambda m: WORDS[m.group(0).lower()] if proper(m.group(0)) else m.group(0), s)
    return re.sub(r"(?<=\S) I (?=\S)", " i ", out)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    for t in ["Kocham Wolnosc", "Chlopcy Z Placu Broni", "Na Zawsze I Na Wiecznosc", "I Like", "Ona Jest Ze Snu",
              "Wiem Ze Jestes Tam", "Slodkiego Milego Zycia", "Kuba I Kuba", "Chłopaki", "I Want To Break Free",
              "Dziewczyna Bez Zeba Na Przedzie", "Dzem", "Whisky", "Jeszcze Sie Tam Zagiel Bieli"]:
        print(f"{t!r:40} -> {fix(t)!r}")
