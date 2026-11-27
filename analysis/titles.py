"""Porządkuje zapis tytułów i wykonawców z archiwum playlist.

Archiwum zapisuje wszystko „Każdym Słowem Wielką Literą”, gubi polskie znaki i apostrofy
(„Don"T”, „Don`t”, „Dont”), a część wpisów ma ucięte nawiasy albo zbędne spacje. Tu:

1. `fix()` / `fix_artist()` poprawiają jedno pole: apostrofy, odstępy, nawiasy, skróty („Mr.big” -> „Mr. Big”),
   inicjały („R.e.m.” -> „R.E.M.”), liczby rzymskie, akronimy („Abba” -> „ABBA”), polskie znaki ze słownika.
2. `Learned` uczy się polskich znaków z samych danych: jeśli słowo występuje w poprawnie zapisanych
   tytułach tylko w wersji z polskimi znakami („Wesoło”), poprawiamy je też tam, gdzie archiwum je zgubiło.

Poprawnie zapisane pola zostają nietknięte.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict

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
    "wracac": "wracać", "chrusniak": "chruśniak", "mogles": "mogłeś", "przestac": "przestać", "skrzywdziles": "skrzywdziłeś", "tesciu": "teściu", "malinowy": "malinowy", "moge": "mogę", "krol": "król", "smierc": "śmierć", "aniol": "anioł",
    "kochac": "kochać", "zyc": "żyć", "zapomniec": "zapomnieć", "wygrac": "wygrać", "slowa": "słowa", "dac": "dać", "znikne": "zniknę", "ktorym": "którym", "malym": "małym", "bylem": "byłem", "bylam": "byłam", "bylo": "było", "glowie": "głowie", "opowiesc": "opowieść",
    "szczesliwego": "szczęśliwego", "ciagnik": "ciągnik", "chlopcem": "chłopcem", "swieczke": "świeczkę",
    "miedzy": "między", "rade": "radę", "pojde": "pójdę", "zaloga": "załoga", "klamstw": "kłamstw", "kola": "koła",
    "znalazlam": "znalazłam", "biala": "biała", "bialy": "biały", "prad": "prąd", "pytan": "pytań", "radosci": "radości",
    "samotnosci": "samotności", "twarza": "twarzą", "zle": "źle", "sniezka": "śnieżka", "blekitnego": "błękitnego",
    "mowil": "mówił", "golebi": "gołębi", "skamieniale": "skamieniałe", "spiewac": "śpiewać", "tanczyc": "tańczyć",
    "tancz": "tańcz", "glupia": "głupia", "wieza": "wieża", "jozek": "józek", "daruje": "daruję", "spij": "śpij",
    "wazne": "ważne", "zlocie": "złocie", "zaczna": "zaczną", "wiecej": "więcej", "rob": "rób", "halasu": "hałasu",
    "srodku": "środku", "placza": "płaczą", "chlopaki": "chłopaki", "dzien": "dzień", "ramie": "ramię",
    "mialabym": "miałabym", "powiedziec": "powiedzieć",
    # nazwy własne
    "dzem": "Dżem", "chlopcy": "Chłopcy", "oddzial": "Oddział", "zamkniety": "Zamknięty", "czeslaw": "Czesław",
    "dabrowska": "Dąbrowska", "lipinski": "Lipiński", "gawlinski": "Gawliński", "gassowski": "Gąssowski",
    "podsiadlo": "Podsiadło", "zawialow": "Zawiałow", "mily": "Miły", "snieg": "Śnieg", "krolowa": "królowa",
    "sosnicka": "Sośnicka", "kopczynska": "Kopczyńska", "sedzia": "Sędzia", "kiljanski": "Kiljański",
    "gorniak": "Górniak", "wronska": "Wrońska", "frackowiak": "Frąckowiak", "lobaszewska": "Łobaszewska",
    "grazyna": "Grażyna", "stanislaw": "Stanisław", "zdzislawa": "Zdzisława", "wladyslaw": "Władysław", "boleslaw": "Bolesław",
    "miroslaw": "Mirosław", "jaroslaw": "Jarosław", "radoslaw": "Radosław", "przemyslaw": "Przemysław",
    "lukasz": "Łukasz", "malgorzata": "Małgorzata", "slawomir": "Sławomir", "pawel": "Paweł", "slawek": "Sławek", "szczesniak": "Szcześniak", "mieczyslaw": "Mieczysław",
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
    "Golec Uorkiestra": "Golec uOrkiestra",
    "Wham": "Wham!",
    "Bobby MC Ferrin": "Bobby McFerrin",
    "Aya Rl": "Aya RL",
    "Kt Tunstall": "KT Tunstall",
    "Między Cisza A Cisza": "Między Ciszą A Ciszą",
    "Mówię Ci Ze": "Mówię Ci, Że",
    "Wszystko Czego Dziś Chce": "Wszystko Czego Dziś Chcę",
    "Za Twoje Kłamstawa": "Za Twoje Kłamstwa",
    "Ac / Dc": "AC/DC",
    "Acdc": "AC/DC",
    "Ac/Dc": "AC/DC",
    "Ke$Ha": "Kesha",
    "Malcolm MC Laren": "Malcolm McLaren",
    "Vix.n": "Vix.N",
}

# krótkie słowa, które istnieją też w innych językach („Sie” po niemiecku, „Sa” po włosku, „Mala” po hiszpańsku)
AMBIGUOUS = {"sa", "sie", "cos", "mala", "cale", "cala", "nia"}
# słowa zdradzające obcy tytuł; wystarczą do rozstrzygnięcia, gdy jedyne trafienia są dwuznaczne
FOREIGN = {"the", "and", "of", "in", "de", "che", "non", "un", "la", "le", "el", "il", "der", "die", "das", "und",
           "you", "my", "love", "feat", "ti", "amo", "du", "ich", "je", "tu", "es", "que", "no"}
# litery z akcentami spoza polskiego alfabetu: pole jest wtedy na pewno obce
OTHER_ACCENTS = re.compile(r"[àáâãäåæçèéêëìíîïñòôõöøùúûüýÿßÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÔÕÖØÙÚÛÜÝ]")
PL_NO_O = re.compile(r"[ąćęłńśźżĄĆĘŁŃŚŹŻ]")  # polskie litery bez „ó”, które bywa też hiszpańskie („Corazón”)

TOKEN = re.compile(r"[^\W\d_]+")  # całe słowa, także z obcymi akcentami (nie tniemy „Luísa” na „Lu” i „sa”)

# wielkość liter w całych słowach (klucz małymi literami). Archiwum zamienia akronimy na „Abba”, „Atb”.
# wspólne dla wykonawców i tytułów
WORD_CASE = {
    "t.love": "T.Love", "p.unity": "P.Unity", "jp.cooper": "JP Cooper", "will.i.am": "will.i.am",
    "dj": "DJ", "djs": "DJs", "mc": "MC", "mc's": "MC's", "fm": "FM", "usa": "USA", "gta": "GTA", "mtv": "MTV",
    "tv": "TV", "ufo": "UFO", "dna": "DNA", "uk": "UK", "nyc": "NYC", "vip": "VIP", "bbc": "BBC",
}
# tylko wykonawcy („Sza” w tytule to polskie „Cicho sza”)
ARTIST_CASE = {
    "abba": "ABBA", "atb": "ATB", "omd": "OMD", "lmfao": "LMFAO", "cnco": "CNCO", "mnek": "MNEK", "inxs": "INXS",
    "ub40": "UB40", "tlc": "TLC", "sza": "SZA", "xcx": "XCX", "ca7riel": "CA7RIEL", "pinkpantheress": "PinkPantheress",
    "onerepublic": "OneRepublic", "r3hab": "R3HAB", "tsa": "TSA", "ac/dc": "AC/DC", "a-ha": "a-ha", "djz": "DJz",
    "bsk": "BSK", "hi-tack": "Hi-Tack", "nrd1": "NRD1", "jhn": "JHN", "leann": "LeAnn", "mcfly": "McFly", "mj": "MJ",
    "cvc": "CVC", "jvke": "JVKE", "(g)i-dle": "(G)I-DLE", "kt": "KT", "jp": "JP",
}
# tylko tytuły
TITLE_CASE = {
    "rmb": "RMB", "bwv": "BWV", "hwv": "HWV", "bff": "BFF", "bpm": "BPM", "dtmf": "DtMF", "xd": "XD", "pkp": "PKP",
    "btw": "BTW", "nvm": "NVM", "xxl": "XXL", "ok": "OK", "sos": "SOS", "rmx": "RMX",
}
ROMAN = {"ii", "iii", "iv", "vii", "viii", "ix", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix"}
ROMAN_AFTER = {"gta", "auto", "part", "część", "akt", "act", "vol", "nr", "no", "op"}  # „VI” tylko po tych słowach
ROMAN_BEFORE = {"symfonia", "sonata", "koncert", "suita", "kwartet", "rapsodia", "polonez", "mazurek", "symphony"}
ABBR = re.compile(r"\b(Mr|Mrs|Dr|St|Jr|Ms)\.(?=[^\W\d_])")
APOS_IN = re.compile(r"(?<=[^\W\d_])[\"`’´‘](?=[^\W\d_])")       # Don"t, Don`t, Don’t -> Don't
APOS_END = re.compile(r"(?<=[^\W\d_]in)[\"`’´](?=[\s),]|$)", re.I)    # Livin" On, Shakin` -> Livin', Shakin'
APOS_N = re.compile(r"(?<=\s)N[\"`’´](?=\s)")                         # Guns N" Roses
INITIALS = re.compile(r"(?<![^\s(\-/&,])((?:[^\W\d_]\.){2,})(?=[\s),!?]|$)")    # R.e.m. -> R.E.M.
INITIAL_WORD = re.compile(r"(?<![^\s(\-/&,])((?:[^\W\d_]\.)+)([^\W\d_]{2,})")    # C.c.catch -> C.C. Catch
LOWER_PL = "a-ząćęłńóśźż"


TITLE_MAP = {**WORD_CASE, **TITLE_CASE}
ARTIST_MAP = {**WORD_CASE, **ARTIST_CASE}


def _nfc(s: str) -> str:
    # część źródeł zapisuje „ś” jako „s” + osobny znak akcentu; sklejamy to w jedną literę
    return unicodedata.normalize("NFC", s)


def _case(src: str, dst: str) -> str:
    if dst[0].isupper():  # nazwa własna
        return dst
    if src.isupper() and len(src) > 1:
        return dst.upper()
    if src[0].isupper():
        return dst[0].upper() + dst[1:]
    return dst


def tidy(s: str) -> str:
    """Interpunkcja i odstępy: apostrofy, spacje przy przecinkach i nawiasach, nawiasy kwadratowe i niedomknięte."""
    s = _nfc(s).replace("‐", "-").replace(" ", " ")
    s = re.sub(r"^[\s\-–—]+(?=\S)", "", s)  # „- Aya Rl” (puste pole przed myślnikiem w archiwum)
    if len(s) > 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1]
    s = re.sub(r"\s(feat|ft)\.(?=[^\W\d_])", r" \1. ", s, flags=re.I)  # „Ft.tomasz” -> „Ft. tomasz”
    s = APOS_IN.sub("'", s)
    s = APOS_END.sub("'", s)
    s = APOS_N.sub("N' ", s)
    s = re.sub(r"(?<=[^\W\d_]{2})'([A-Z])", lambda m: "'" + m.group(1).lower(), s)   # Don'T -> Don't
    s = re.sub(r"\bI'([A-Z])", lambda m: "I'" + m.group(1).lower(), s)                 # I'M -> I'm
    s = re.sub(r"\bO'([a-z])", lambda m: "O'" + m.group(1).upper(), s)                 # O'connor -> O'Connor
    s = s.replace("[", "(").replace("]", ")")
    s = re.sub(r"\(\s+", "(", s)
    s = re.sub(r"\s+\)", ")", s)
    s = re.sub(r"(?<=[^\s(\-])\(", " (", s)              # Song(It's -> Song (It's
    s = re.sub(r"\s+([,!?;])", r"\1", s)                 # Robisz ? -> Robisz?
    s = re.sub(r",(?=[^\W\d_])", ", ", s)                # Boom,boom -> Boom, Boom (archiwum pisze każde słowo wielką)
    s = re.sub(rf"(?<=[^\W\d_], )([{LOWER_PL}])", lambda m: m.group(1).upper(), s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    if s.count("(") > s.count(")") and not s.endswith("("):
        s += ")" * (s.count("(") - s.count(")"))         # „Talking Body (Kream Remix” bez domknięcia
    return s


def recase(s: str, case_map: dict) -> str:
    """Wielkość liter tam, gdzie archiwum ją zepsuło. `case_map`: akronimy dla tego pola."""
    s = ABBR.sub(lambda m: m.group(1) + ". ", s)                                   # Mr.big -> Mr. big

    def initial_word(m):
        whole = m.group(0)
        if whole.lower() in case_map:  # „T.love” to nazwa zespołu, nie inicjał
            return case_map[whole.lower()]
        return m.group(1).upper() + " " + m.group(2)
    s = INITIAL_WORD.sub(initial_word, s)                                          # C.c.catch -> C.C. catch
    s = INITIALS.sub(lambda m: m.group(1).upper(), s)                              # R.e.m. -> R.E.M.
    s = re.sub(r"(?<![^\s(])((?:[^\W\d_]\.){2,}[^\W\d_])(?=[\s),!?]|$)", lambda m: m.group(1).upper(), s)  # V.i.p
    s = re.sub(rf"(?<=\s)\.([{LOWER_PL}])", lambda m: "." + m.group(1).upper(), s)  # Anderson .paak -> .Paak
    s = re.sub(rf"(\.{{2,}})([{LOWER_PL}])", lambda m: m.group(1) + m.group(2).upper(), s)  # ...baby -> ...Baby
    s = re.sub(r"\bMc([a-z])(?=[a-z])", lambda m: "Mc" + m.group(1).upper(), s)   # Mcnown -> McNown
    s = re.sub(r"(?<=[a-z]\d)([A-Z])(?=[a-z])", lambda m: m.group(1).lower(), s)   # Sp3Ctrum -> Sp3ctrum
    s = re.sub(r"(?<=\d)(St|Nd|Rd|Th)\b", lambda m: m.group(1).lower(), s)          # 25Th -> 25th
    s = re.sub(rf'(?<=[\s(])"([{LOWER_PL}])', lambda m: '"' + m.group(1).upper(), s)  # Filmu "polskie -> "Polskie
    out, prev = [], ""
    toks = re.split(r"(\s+)", s)
    words = [t.strip("()!?,.:;\"'").lower() for t in toks]
    for i, tok in enumerate(toks):
        core = tok.strip("()!?,.:;\"'")
        low = core.lower()
        nxt = words[i + 2] if i + 2 < len(words) else ""
        new = core
        if low in case_map:
            new = case_map[low]
        elif low in ROMAN or (low in ("vi", "xi") and (prev in ROMAN_AFTER or nxt in ROMAN_BEFORE)):
            new = core.upper()
        if core and new != core:
            tok = tok.replace(core, new, 1)
        if tok.strip():
            prev = low
        out.append(tok)
    s = "".join(out)
    # słowo po skrócie albo inicjale, które archiwum zostawiło małą literą („Mr. big”, „C.C. catch”)
    s = re.sub(rf"(?<=\b(?:Mr|Dr|St|Jr|Ms)\. )([{LOWER_PL}])", lambda m: m.group(1).upper(), s)
    s = re.sub(rf"(?<=[A-Z]\. )([{LOWER_PL}])", lambda m: m.group(1).upper(), s)
    return s


def _dict_word(w: str, proper_only: bool = False) -> str:
    """Słowo ze słownika WORDS, także gdy archiwum zgubiło tylko część znaków („Milości” -> „Miłości”)."""
    key = pl_fold(w.lower())
    dst = WORDS.get(key)
    if not dst or (proper_only and not dst[0].isupper()):
        return w
    if len(PL.findall(dst)) <= len(PL.findall(w)):
        return w
    return _case(w, dst)


def _polish_and(s: str) -> str:
    # w polskim tytule spójnik „I” zapisujemy małą literą (nie na początku)
    return re.sub(r"(?<=\S) I (?=\S)", " i ", s)


# ------------------------------------------------------------------ zapis zdaniowy polskich tytułów
# Archiwum pisze „Mój Jest Ten Kawałek Podłogi”, po polsku poprawnie jest „Mój jest ten kawałek podłogi”.
# Wielką literą zostają: pierwsze słowo, słowo po „. ! ? -”, akronimy i nazwy własne z listy poniżej
# (zebranej ze wszystkich polskich tytułów w naszych danych). Tytułów muzyki klasycznej, tytułów
# z angielskimi słowami i tego, co w cudzysłowie, nie ruszamy.
PROPER = {
    # państwa, miasta, miejsca
    "polska", "polski", "polsce", "polskę", "polską", "polsko", "warszawa", "warszawy", "warszawie", "warszawą",
    "warszawę", "warszawo", "wisła", "wisły", "wisłą", "wiśle", "bełz", "gdańsk", "gdańska", "gdańsku", "kraków",
    "krakowa", "krakowie", "zakopane", "zakopanem", "racibórz", "oslo", "seattle", "londyn", "londynie", "paryż",
    "paryża", "paryżu", "rio", "lwów", "lwowa", "lwowie", "szczecin", "opole", "cisnej", "cisna", "milanówku",
    "moskwa", "moskwy", "edinbra", "bostonu", "boston", "jork", "jorku", "houston", "miami", "portofino", "ameryka",
    "ameryki", "ameryce", "francja", "francji", "irlandię", "irlandie", "irlandia", "czechosłowacji", "bośni",
    "ukrainie", "ukraina", "ukrainy", "bangladeszu", "babel", "rzym", "rzymie", "kadyksie", "wladywostock",
    "bahamy", "soliną", "solina", "wenus", "europa", "europy", "europie", "berlin", "berlinie", "wiedeń", "tokio",
    "hollywood", "afryka", "afryki", "azja", "kaukaz", "tatry", "tatrach", "bałtyk", "bałtyku", "mazury", "mazurach",
    "sopot", "sopocie", "łódź", "łodzi", "poznań", "poznaniu", "wrocław", "wrocławiu", "lublin", "toruń", "katowice",
    "chałupy", "jastarnia", "hel", "helu", "kazimierz", "zanzibar", "kalifornia", "kalifornii", "teksas", "meksyk",
    "hawana", "kuba", "kuby", "kubie", "hiszpania", "hiszpanii", "włochy", "włoszech", "niemcy", "niemczech",
    "rosja", "rosji", "praga", "pragę", "pradze", "budapeszt", "wenecja", "wenecji", "neapol", "bieszczady",
    "bieszczadach", "podhale", "śląsk", "śląska", "śląsku", "mokotów", "mokotowie", "pragi", "ursynów", "żoliborz",
    # narody i mieszkańcy krajów (po polsku wielką literą)
    "polak", "polacy", "polaków", "polakiem", "polka", "polką", "słowianie", "słowian", "rosjanie", "niemiec",
    "cygan", "cyganka", "cyganie", "żyd", "żydzi", "amerykanin", "amerykanie", "francuz", "anglik",
    # imiona, nazwiska, postaci
    "marilyn", "marylin", "monroe", "herbert", "anna", "anny", "annę", "ania", "ani", "ewka", "ewa", "ewą", "ewy",
    "ela", "elka", "ryśka", "rysiek", "żuławski", "wokulski", "osiecka", "osieckiej", "agnieszka", "agnieszki",
    "magda", "magdą", "magdy", "maggie", "netta", "nettą", "mańka", "tomasz", "organek", "tim", "buckley",
    "porter", "feluś", "xavery", "loren", "kołłątaj", "kofta", "piotr", "piotrem", "piotrek", "piotruś", "pocahontas",
    "chagal", "chagall", "marta", "marty", "zaucha", "michał", "sarapata", "dymnej", "elvis", "presley", "bacharach",
    "stacha", "matysiaka", "alicja", "alicją", "julia", "julią", "julii", "rebeka", "kalego", "młynarski",
    "ferreira", "wiśniewski", "kacperczyk", "fela", "sybilla", "drozda", "peruna", "perun", "eleny", "ludmiła",
    "eurydyka", "leśmian", "różewicz", "holberga", "kramera", "żywago", "jolka", "jolki", "aleksandra", "albert",
    "józek", "józka", "maciek", "zosia", "kasia", "basia", "jaś", "małgośka", "agata", "monika", "marysia",
    "maryla", "romeo", "julio", "kopernik", "chopin", "chopina", "mozart", "beethoven", "dąbrowskiego", "jana",
    "pawła", "kościuszko", "mikołaj", "mikołaja", "jezus", "jezusa", "chrystus", "maryja", "maryjo", "bóg",
    "boga", "bogiem", "bogu", "boże", "bożego", "bog", "madonna", "rolling", "stones", "cyc", "lennon", "dylan",
    "napoleon", "kleopatra", "tarzan", "batman", "superman", "pinokio", "kopciuszek", "śnieżka", "śnieżki",
    "hamlet", "faust", "fausta", "don", "kichot", "casanova", "lolita", "carmen", "elena", "rocky", "tarantino",
    "trójka", "trójce", "trójki", "kayax", "storytel", "batory", "jantar", "bonnie", "clyde", "romea",
    "edyta", "kayah", "maryli", "niemen", "niemena", "grechuta", "wodecki", "krawczyk", "poświatowska",
    "poświatowskiej", "soyka", "sojka", "zet",
}
# popularne imiona i zdrobnienia (na zapas, dla nowych piosenek); bez takich, które są też zwykłymi słowami
# („Róża”, „Jagoda”, „Malina”, „Wiktoria”, „Nadzieja”)
FIRST_NAMES = """
adam adama adamie ada ala ali alka amelia andrzej andrzeja ania aniu antek antoni asia asiu baśka bartek basia
beata bogdan bożena celina czesiek darek daria dawid dominik dominika dorota ela elżbieta emil emilka ewa ewka
filip franek gabi gosia gosiu grażyna grześ grzesiek halina hania haniu helena henio iga igor ilona irena iwona
iza izabela jacek jadzia jagna janek janka janusz jarek jasiu jasio jola jolanta józef józia julek julka kamil
karol karolina kasia kasiu kasieńka kaśka kaśki krysia krystyna krzyś krzysiek kuba kubuś lena leon lucyna
łucja magda magdalena maja majka maciek maćku małgosia marcin marek mariola marta marysia maryśka mateusz
michał michasia mietek mikołaj milena mirek monika natalia nina ola oleńka olek oliwia patrycja paula paweł
piotrek rafał renata robert romek ryszard ryszarda sabina seba sebastian staś stasiek sylwia szymon tadek
tereska teresa tomek tosia tymek urszula wanda weronika wiesiek witek władek wojtek zbyszek zdzisiek zosia zuzia
zuzanna zuzka zygmunt janku jasiek antosia franka
""".split()
PROPER |= set(FIRST_NAMES)
# słowa, które zapis zdaniowy zamienił na małą literę (słowo -> przykładowy tytuł); stats.py robi z tego
# raport nowych słów do przejrzenia, bo nowe imię czy miasto spoza listy dostałoby małą literę
LOWERED: dict = {}
# nazwy z dwóch słów, z których pierwsze bez drugiego piszemy małą literą
PROPER_PAIRS = {("nowy", "jork"), ("nowego", "jorku"), ("nowym", "jorku"), ("wszystkich", "świętych"),
                ("boże", "narodzenie"), ("bożego", "narodzenia"), ("dzikim", "zachodzie"), ("dziki", "zachód"),
                ("morze", "czerwone"), ("morza", "czerwonego"), ("morze", "bałtyckie"), ("biały", "dom")}
CLASSICAL = re.compile(
    r"\b(?:op|opus|nr|no|dur|moll|bwv|kv|hwv|suita|suity|symfonia|symfonii|koncert|sonata|uwertura|polonez|mazurek|"
    r"preludium|etiuda|nokturn|kwartet|kwintet|serenada|rapsodia|aria|allegro|andante|adagio|largo|presto|"
    r"scherzo|menuet|fantazja|balet|opera|oratorium|kantata|msza|requiem|część|cz|akt|aktu)\b|\(\d+\)", re.I)
# angielskie słowa: tytuł mieszany („I Love Polska”) zostawiamy tak, jak go zapisano
EN_MARK = {"the", "and", "of", "you", "love", "your", "is", "are", "with", "for", "me", "baby", "don't", "it's", "i'm"}
EN_IN_BRACKET = EN_MARK | {"oh", "like", "that", "by", "u", "feat", "my", "yeah", "hey", "no"}  # „(My Oh My)”
SMALL = {"a", "i", "o", "u", "w", "z"}  # jednoliterowe polskie słowa piszemy małą literą
WORD_RE = r"[^\W\d_]+(?:'[^\W\d_]+)?"  # całe słowa z polskimi literami („być”, nie „by”)


def _sentence_word(w: str, keep_cap: bool, prev: str, nxt: str = "") -> str:
    core = re.sub(r"^[^\w]+|[^\w]+$", "", w)
    if not core:
        return w
    if keep_cap:  # pierwsze słowo: wielka litera tylko na początku („Raz-dwa-raz-dwa”)
        parts = core.split("-")
        rest = [x if x.lower() in PROPER or x.isupper() else x.lower() for x in parts[1:]]
        return w.replace(core, "-".join([parts[0]] + rest), 1)
    low = core.lower()
    if (len(core) > 1 and core.isupper()) or re.search(r"\d", core) or re.search(r"[a-ząćęłńóśźż][A-ZĄĆĘŁŃÓŚŹŻ]", core):
        return w  # akronimy, „2K88”, „McRae”
    if low in PROPER or (prev, low) in PROPER_PAIRS:
        return w
    if len(core) == 1 and (low not in SMALL or len(prev) == 1 or len(nxt) == 1):
        return w  # „Magdą K.”, „Polska A B C i D”
    if WORDS.get(low, "x")[0].isupper():
        return w  # nazwy własne ze słownika („Dżem”)
    if "..." in core or "…" in core:
        return w  # „Deszcz...Ela”: nie wiadomo, gdzie kończy się zdanie
    # po ukośniku zaczyna się drugi tytuł („Papierki po bajecznych/Niebo”): jego pierwsze słowo zostaje
    first, *after = core.split("/")
    new = "-".join(x.lower() for x in first.split("-"))
    if after:
        new = "/".join([new] + after)
    if new != core:
        LOWERED.setdefault(low, w)
    return w.replace(core, new, 1)


def _sentence_segment(seg: str, cap_first: bool) -> str:
    out, cap, prev = [], cap_first, ""
    toks = re.split(r"(\s+)", seg)
    words = [t for t in toks if t.strip()]
    lows = [re.sub(r"^[^\w]+|[^\w]+$", "", t).lower() for t in words]
    i = 0
    for tok in toks:
        if not tok.strip():
            out.append(tok)
            continue
        nxt = lows[i + 1] if i + 1 < len(lows) else ""
        new = _sentence_word(tok, cap, prev, nxt)
        # pierwsze słowo pary („Nowego” przed „Jorku”) też zostaje wielką literą
        if (lows[i], nxt) in PROPER_PAIRS:
            new = tok
        out.append(new)
        prev = lows[i]
        cap = tok in ("-", "–") or tok.endswith((".", "!", "?", "…")) and not re.fullmatch(r"[A-ZĄĆĘŁŃÓŚŹŻ]\.", tok)
        i += 1
    return "".join(out)


def polish_sentence_case(s: str) -> str:
    """„Mój Jest Ten Kawałek Podłogi” -> „Mój jest ten kawałek podłogi”. Tylko dla tytułów polskich."""
    if not looks_polish(s) or CLASSICAL.search(s):
        return s
    if any(w in EN_MARK for w in re.findall(WORD_RE, re.sub(r"\([^()]*\)", "", s.lower()))):
        return s
    parts = re.split(r'(\([^()]*\)|"[^"]*"|„[^”]*”)', s)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:  # nawias albo cudzysłów
            inner = part[1:-1]
            # podtytuł polskiego tytułu („Powiedz mi (kto w tych oczach mieszka)”), ale nie „(Live)”, „(Gromee Remix)”
            if (part[0] == "(" and not re.search(r"\b(?:live|remix|mix|edit|version|unplugged|acoustic|mtv|rework|instrumental|short)\b", inner, re.I)
                    and not any(w in EN_IN_BRACKET for w in re.findall(WORD_RE, inner.lower()))
                    and not re.search(r"\d", inner)):
                out.append("(" + _sentence_segment(inner, False) + ")")
            else:
                out.append(part)  # tytuł filmu w cudzysłowie, „(Live)”, obcy dopisek: bez zmian
        else:
            out.append(_sentence_segment(part, i == 0 or not "".join(out).strip()))
    return "".join(out)


def fix(s: str, sentence: bool = True) -> str:
    """Tytuł utworu: interpunkcja, dopiski, wielkość liter, polskie znaki i (gdy sentence=True)
    zapis zdaniowy polskich tytułów. songs.prepare() robi zapis zdaniowy osobno, bo zna wykonawcę."""
    if not s:
        return s
    return polish_sentence_case(_fix(s)) if sentence else _fix(s)


def _fix(s: str) -> str:
    if not s:
        return s
    s = tidy(s)
    s = strip_notes(s)  # bez „(Feat. X)”, „(Radio Edit)”, „[From …]” itp.
    if s in EXACT:
        return EXACT[s]
    s = recase(s, TITLE_MAP)
    if s[:1].isalpha() and s[:1].islower():
        s = s[0].upper() + s[1:]   # „…baby” albo „"i've …"” po usunięciu znaków z początku
    if OTHER_ACCENTS.search(s):
        return s
    if PL.search(s):
        if not looks_polish(s):
            return s
        # tytuł ma już polskie litery, ale archiwum zgubiło je w części słów („Lubię Wracac Tam Gdzie Bylem”)
        return _polish_and(TOKEN.sub(lambda m: _dict_word(m.group(0)), s))
    tokens = [w.lower() for w in TOKEN.findall(s)]
    hits = [w for w in tokens if w in WORDS and w not in NEUTRAL]
    if not hits:
        return _polish_and(s) if looks_polish(s) else s
    if all(h in AMBIGUOUS for h in hits) and (len(tokens) == 1 or any(w in FOREIGN for w in tokens)):
        return s  # „Mala”, „Alles Erzählte Sie”, „Non Sa Dire Addio”
    out = TOKEN.sub(lambda m: _case(m.group(0), WORDS[m.group(0).lower()]) if m.group(0).lower() in WORDS else m.group(0), s)
    return _polish_and(out)


def fix_artist(s: str) -> str:
    """Wykonawca: interpunkcja, wielkość liter, nazwy własne ze słownika („Dzem” -> „Dżem”). Zwykłych słów
    nie ruszamy, bo psuły obce nazwy („Nia Smith” -> „Nią Smith”, „John Cale” -> „John Całe”)."""
    if not s:
        return s
    s = tidy(s)
    s = re.sub(rf"(?<=[^\W\d_])/([{LOWER_PL}])", lambda m: " / " + m.group(1).upper(), s)  # Avicii/rita -> Avicii / Rita
    s = re.sub(r"\bD'([a-z])", lambda m: "D'" + m.group(1).upper(), s)                   # D'agostino -> D'Agostino
    s = re.sub(r"\s+'\d{2}\b.*$", "", s)  # Nowy Świat dopisuje rok i album: „Tool '06 10000 Days” -> „Tool”
    if s in EXACT:
        return EXACT[s]
    s = recase(s, ARTIST_MAP)
    if s in EXACT:
        return EXACT[s]
    if OTHER_ACCENTS.search(s):
        return s
    if PL.search(s):
        s = TOKEN.sub(lambda m: _dict_word(m.group(0), proper_only=True), s)  # „Zdzisława Sosnicka”
        return re.sub(r"(?<=\S) I (?=\S)", " i ", s)
    proper = lambda w: w.lower() in WORDS and WORDS[w.lower()][0].isupper()  # noqa: E731
    if not any(proper(w) for w in TOKEN.findall(s)):
        return s
    out = TOKEN.sub(lambda m: WORDS[m.group(0).lower()] if proper(m.group(0)) else m.group(0), s)
    return re.sub(r"(?<=\S) I (?=\S)", " i ", out)


# ------------------------------------------------------------------ czy tytuł jest polski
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


def looks_polish(title: str) -> bool:
    """Szacunek: czy tytuł jest po polsku (polskie litery albo typowe polskie słowa)."""
    if OTHER_ACCENTS.search(title):
        return False
    if PL_NO_O.search(title):
        return True
    words = re.findall(r"[^\W\d_]+", re.sub(r"\s*[\(\[].*?[\)\]]", "", title.lower()))
    hits = [w for w in words if w in PL_WORDS or w in WORDS or pl_fold(w) in WORDS]
    if "ó" in title.lower():  # samo „ó” to za mało: potrzebne jeszcze jakieś polskie słowo
        return bool(hits)
    # jedno krótkie słowo to za mało („Ale”, „Raz”, „Dom” bywają też obce); wystarczą dwa albo jedno dłuższe
    return len(hits) >= 2 or any(len(w) >= 5 for w in hits)


# ------------------------------------------------------------------ polskie znaki wyuczone z danych
_PL_FOLD = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
ARTIST_SEP = re.compile(r"(\s*(?:/|&|,|\+|\bx\b|\bfeat\.?|\bft\.?|\boraz\b|\bi\b|\bvs\.?)\s*)", re.I)


def pl_fold(s: str) -> str:
    return s.translate(_PL_FOLD)


def _artist_chunks(artist: str) -> list[str]:
    """Wykonawca podzielony na osoby; elementy o nieparzystych indeksach to separatory („ / ”, „ & ”)."""
    return ARTIST_SEP.split(artist)


class Learned:
    """Polskie znaki wyuczone z danych.

    Słowo poprawiamy tylko wtedy, gdy w tytułach zapisanych z polskimi znakami występuje WYŁĄCZNIE w jednej
    wersji z polskimi literami (np. „Wesoło”, nigdy „Wesolo”). Słowa poprawne w obu wersjach („ze”/„że”,
    „lata”/„łata”) mają w poprawnych tytułach obie formy, więc ich nie ruszamy. Poprawiamy tylko tytuły, które
    wyglądają na polskie (polska litera, typowe polskie słowo albo co najmniej dwa wyuczone słowa).

    Wykonawców poprawiamy tylko w całości: „Krzysztof Kiljanski” -> „Krzysztof Kiljański”, jeśli dokładnie taki
    wykonawca występuje gdzie indziej z polskimi znakami i oba zapisy mają wspólną piosenkę.
    Pojedynczych słów w nazwach nie ruszamy („Mala Rodriguez”).
    """

    def __init__(self, pairs):
        forms, plain = defaultdict(Counter), Counter()
        artist_forms = defaultdict(Counter)
        artist_titles = defaultdict(lambda: defaultdict(set))
        for (artist, title), n in Counter(pairs).items():
            if PL.search(title) and not OTHER_ACCENTS.search(title):
                for w in TOKEN.findall(title):
                    low = w.lower()
                    if PL.search(low):
                        forms[pl_fold(low)][low] += n
                    else:
                        plain[low] += n
            # klucz = cały skład wykonawców, żeby „Karaś” z duetu „Karaś / Rogucki” nie trafił do „Filatov & Karas”
            group = _group_key(artist)
            for i, part in enumerate(_artist_chunks(artist)):
                if i % 2 == 0 and part.strip():
                    key = (group, pl_fold(part.strip().lower()))
                    artist_forms[key][part.strip()] += n
                    artist_titles[key][part.strip()].add(pl_fold(title.lower()))
        self.words = {}
        for key, c in forms.items():
            form, n = c.most_common(1)[0]
            # „plain” liczy też tytuły, w których archiwum zgubiło znaki tylko częściowo, więc dopuszczamy
            # niewielki udział formy bez znaków
            if len(key) >= 3 and n >= 2 and plain.get(key, 0) <= 0.25 * n and n >= 0.8 * sum(c.values()):
                self.words[key] = form
        self.artists = {}
        for key, c in artist_forms.items():
            if len(c) < 2:
                continue
            # najczęstszy zapis z polskimi literami (co najmniej 3 emisje): „Księga Żywiołów”, a nie rzadka
            # literówka „Żywiółów”. Zamieniamy tylko wtedy, gdy oba zapisy mają wspólną piosenkę, czyli to na
            # pewno ten sam wykonawca: „Filatov & Karas” to nie „Karaś”, a „Nikos” to nie „Nikoś”.
            pl_forms = [f for f in c if PL.search(f) and c[f] >= 3]
            if not pl_forms:
                continue
            best = max(pl_forms, key=lambda f: c[f])
            others = set().union(*(artist_titles[key][f] for f in c if f != best))
            if artist_titles[key][best] & others:
                self.artists[key] = best

    def title(self, s: str) -> str:
        if not s or OTHER_ACCENTS.search(s):
            return s
        hits = [w for w in TOKEN.findall(s) if w.lower() in self.words]
        if not hits or not (PL.search(s) or looks_polish(s) or len(hits) >= 2):
            return s
        out = TOKEN.sub(lambda m: _case(m.group(0), self.words[m.group(0).lower()])
                        if m.group(0).lower() in self.words else m.group(0), s)
        return _polish_and(out)

    def artist(self, s: str) -> str:
        if not s or not self.artists:
            return s
        chunks, group = _artist_chunks(s), _group_key(s)
        return "".join(self.artists.get((group, pl_fold(c.strip().lower())), c) if i % 2 == 0 and c.strip() else c
                       for i, c in enumerate(chunks))


def _group_key(artist: str) -> frozenset:
    return frozenset(pl_fold(c.strip().lower()) for i, c in enumerate(_artist_chunks(artist)) if i % 2 == 0 and c.strip())


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    for t in ["Kocham Wolnosc", "Chlopcy Z Placu Broni", "Na Zawsze I Na Wiecznosc", "I Like", "Ona Jest Ze Snu",
              "Wiem Ze Jestes Tam", "Slodkiego Milego Zycia", "Kuba I Kuba", "Chłopaki", "I Want To Break Free",
              "Dziewczyna Bez Zeba Na Przedzie", "Dzem", "Whisky", "Jeszcze Sie Tam Zagiel Bieli",
              'Ain"T In La', "Don`t Forget (About Me)", "Talking Body (Kream Remix", "St.elmo's Fire (Man In Motion)",
              "...baby One More Time", "Tak...tak...to Ja", "Kocham Cię ,Kochanie Moje", "Co Ty Tutaj Robisz ?",
              "Angie( Short)", "The Shoop Shoop Song(It's In His Kiss)", "Born In The U.s.a.", "Go Easy (Gta Vi)",
              "Carmen (Wstęp Do Iv Aktu)", "Moja I Twoja Nadzieja", '"i"ve Seen That Face Before (Libertango)"',
              'Livin" On A Prayer', "Dracula [Jennie Remix]", "V.i.p", "Boom,boom,boom,boom!!", "Who’S That Girl",
              "Flashdance...what A Feeling", "Mambo No.5", "Ii Suita Na Orkiestrę Jazzową (6)", "I Love Rock`n`roll"]:
        print(f"{t!r:45} -> {fix(t)!r}")
    for a in ["Abba", "Atb", "Mr.big", "Dr.alban", "C.c.catch", "R.e.m.", "Tate Mcrae", 'Guns N" Roses', "Shakin` Stevens",
              "Sinead O'connor", 'Gigi D"agostino', "Avicii/rita Ora", "Ca7Riel & Paco Amoroso", "- Aya Rl",
              "Fontaines D.c.", "Sophie B.hawkins", "Will.i.am", "Przemek.pro", "Kuba I Kuba", "Onerepublic",
              "Włodzimierz Korcz I Grzegorz Markowski", "Charli Xcx", "Johann Strauss Ii", "Dj Bobo", "T.love Feat. Kasia",
              "Major League Djz", "Anderson .paak", "Mr. Zoob", "Boney M."]:
        print(f"{a!r:45} -> {fix_artist(a)!r}")
