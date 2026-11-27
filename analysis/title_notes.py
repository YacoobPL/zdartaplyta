"""Usuwa z tytułów dopiski, które nic nie mówią słuchaczowi.

USUWAMY (to wciąż ta sama piosenka, tylko inaczej opisana w playliście):
  - gości: „(Feat. X, Y)”, „[ft. X]”, „… Feat. X” na końcu tytułu – wykonawcy są w osobnym polu,
  - skąd pochodzi: „[From GTA VI]”, „(GTA VI)”, „(From F1 The Movie)”, „(Z filmu …)”,
  - wersję wydawniczą: „(Radio Edit)”, „(Single Version)”, „(Album Version)”, „(Edit)”, „(Original Mix)”,
  - remastering: „(Remastered)”, „(2011 Remaster)”,
  - oznaczenia sklepowe: „(Explicit)”, „(Clean)”, „(Bonus Track)”, „(Official Audio)”.

ZOSTAWIAMY w wyświetlanym tytule (choć przy liczeniu powtórek to ta sama piosenka, zob. songs.py):
  - remiksy, także nazwane: „(Robin Schulz Remix)”, „(Felix Jaehn Radio Edit)”,
  - „(Live)”, „(Acoustic)”, „(MTV Unplugged)”, „(Instrumental)”, „(Demo)”, „(Sped Up)”, covery,
  - wszystko inne w nawiasie, np. „Don't Forget (About Me)”.
"""
from __future__ import annotations

import re

BRACKET = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]")
_FEAT_WORD = r"(?:feat\.?|ft\.?|featuring)(?![a-z])"
NOISE = [re.compile(p, re.I) for p in (
    r"(?:^|.*\s)" + _FEAT_WORD,                                              # goście, także w środku dopisku
    r"^from\s.*(?:movie|film|album|soundtrack|gta|series|musical|picture|netflix|show|game)",
    r"^z filmu\s",
    r"^gta\s?(?:v|vi|iv|6)$",                                             # „(GTA VI)” = z gry
    r"^(?:original\s)?(?:motion picture\s)?soundtrack$",
    r"^(?:original\s)?radio\s(?:edit|version|mix)$",
    r"^wersja radiowa$",
    r"^(?:original\s)?(?:\d{4}\s)?single\s(?:version|edit)$",
    r"^album version$",
    r"^(?:\d{4}\s)?(?:digital\s)?remaster(?:ed)?(?:\s\d{4})?(?:\sversion)?$",
    r"^(?:explicit|clean)(?:\sversion)?$",
    r"^bonus track$",
    r"^edit$",
    r"^original mix$",
    r"^(?:official\s)?(?:audio|video|music video|lyric video)$",
    r"^audio officiel$",
)]
TRAILING_FEAT = re.compile(r"\s+" + _FEAT_WORD + r"\s+\S.*$", re.I)


def strip_notes(title: str) -> str:
    """Zwraca tytuł bez dopisków-szumu. Gdyby po czyszczeniu nic nie zostało, oddaje oryginał."""
    def keep_or_drop(m: re.Match) -> str:
        inside = m.group(1).strip()
        return "" if any(p.search(inside) for p in NOISE) else m.group(0)

    out = BRACKET.sub(keep_or_drop, title)
    # „… Feat. X” bez nawiasu: tylko poza nawiasami, żeby nie uciąć dopisku w połowie
    if "(" not in out and "[" not in out:
        out = TRAILING_FEAT.sub("", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out or title


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    for t in [
        "Flower In A Hurricane (Feat. Tame Impala, Sza, King Gizzard & The Lizard Wizard)",
        "Flower In A Hurricane [From Gtavi]", "Welcome To St. Tropez [Dj Antoine Vs Timati Feat. Kalenna]",
        "Gossip Feat. Tom Morello", "Take Me Back (Robin Schulz Remix)", "Song (Felix Jaehn Radio Edit)",
        "Song (Radio Edit)", "Last Christmas (Remastered)", "Heroes (2017 Remaster)", "Don't Forget (About Me)",
        "Zegarmistrz Światła (Mtv Unplugged)", "Song (Live)", "Go Easy (From Gta Vi: The Album)", "Letter (From Me To You)",
        "Featuring You", "Defeat The Night", "Rmb (Ring My Bell) (Mata Remix)", "Lift Me Up (Featuring X) (Radio Edit)", "(Feat. X)",
    ]:
        print(f"{t!r:85} -> {strip_notes(t)!r}")
