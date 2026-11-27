"""Kiedy piosenka poleci znowu: przewidywanie i jego sprawdzanie na danych z przeszłości.

JAK PRZEWIDUJEMY
  Bierzemy przerwy między kolejnymi emisjami tej piosenki w tej stacji z ostatnich 14 dni.
  1. Świeże przerwy ważą więcej: przerwa sprzed 2 dni liczy się w połowie, sprzed 4 dni w ćwierci itd.
     Stacje co tydzień przesuwają piosenki między rotacjami, więc to, co było dwa tygodnie temu, mało mówi o dziś.
  2. Liczą się tylko przerwy dłuższe niż czas, który już minął od ostatniej emisji. Jeśli piosenki nie było
     od 2 godzin, przerwy 1,5-godzinne już nie wchodzą w grę.
  3. Z tego, co zostało, bierzemy medianę (środek: „ok. 14:35”) i widełki od 1. do 3. kwartyla (różowe pole).
     W połowie przypadków piosenka powinna polecieć w różowym polu.
  Przewidywanie pokazujemy tylko dla piosenek w stałej rotacji (co najmniej 7 emisji w ostatnich 7 dniach),
  gdy mamy co najmniej 6 pasujących przerw, widełki mają najwyżej 2 godziny, a środek wypada w ciągu 8 godzin.

DLACZEGO TAK
  Sprawdziliśmy kilka sposobów na danych z listopada 2026 (symulacja: co pół godziny między 6:00 a 23:00
  pytamy o każdą piosenkę w rotacji i porównujemy z prawdziwą emisją). Mediana błędu dla piosenek,
  o które pytaliśmy: poprzedni sposób (mediana przerw z 30 dni) 40 min, ten 20–22 min. Gorzej wypadły m.in.
  „o tej samej porze co wczoraj” (stacje nie układają dnia według zegara) i liczenie przerw w piosenkach.
"""
from __future__ import annotations

import statistics
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta

HALF_LIFE_D = 2.0     # po ilu dniach przerwa waży połowę
WINDOW_D = 14         # z ilu dni bierzemy przerwy
MIN_PLAYS_7D = 7      # stała rotacja: średnio co najmniej raz dziennie
MAX_BAND = timedelta(hours=2)   # szersze widełki nie mówią nic konkretnego
MAX_AHEAD = timedelta(hours=8)  # dalej w przód przewidywania się nie sprawdzały
MIN_GAPS = 6                    # tyle przerw dłuższych niż czas od ostatniej emisji musi być w danych


def _wq(pairs, p):
    """Kwantyl ważony; pairs = [(wartość, waga)] posortowane rosnąco."""
    tot = sum(w for _, w in pairs)
    acc = 0.0
    for v, w in pairs:
        acc += w
        if acc >= p * tot:
            return v
    return pairs[-1][0]


def next_play(ts: list[float], now: float):
    """ts: znaczniki czasu (sekundy) emisji piosenki, rosnąco, tylko sprzed `now`.
    Zwraca (środek, dół, góra) jako znaczniki czasu albo None, gdy nie da się nic sensownie powiedzieć."""
    if len(ts) < 4:
        return None
    if len(ts) - bisect_left(ts, now - 7 * 86400) < MIN_PLAYS_7D:
        return None
    seg = ts[bisect_left(ts, now - WINDOW_D * 86400):]
    last = ts[-1]
    elapsed = now - last
    pairs = []
    for a, b in zip(seg, seg[1:]):
        g = b - a
        if g > elapsed:
            pairs.append((g - elapsed, 0.5 ** ((now - b) / 86400 / HALF_LIFE_D)))
    # za mało przerw dłuższych niż to, co już minęło: piosenka mogła wypaść z rotacji, a z 3–4 przerw
    # wychodziły złudnie wąskie widełki (stacje z małą rotacją myliły się wtedy o wiele godzin)
    if len(pairs) < MIN_GAPS:
        return None
    pairs.sort()
    mid, lo, hi = (now + _wq(pairs, p) for p in (0.5, 0.25, 0.75))
    if hi - lo > MAX_BAND.total_seconds() or mid - now > MAX_AHEAD.total_seconds():
        return None
    return mid, lo, hi


def accuracy(rows, end: datetime, test_days: int = 7):
    """Sprawdza przewidywania na ostatnich `test_days` pełnych dobach, tak jak widzi je użytkownik:
    co 30 minut od 6:00 do 22:30 pytamy o każdą piosenkę, dla której strona pokazałaby przewidywanie,
    licząc tylko z danych sprzed tej chwili, i porównujemy z pierwszą prawdziwą emisją po niej."""
    per = defaultdict(lambda: defaultdict(list))
    for st, ts, sid, _, _ in rows:
        per[st][sid].append(datetime.fromisoformat(ts).timestamp())
    out = {}
    for st, songs in per.items():
        for v in songs.values():
            v.sort()
        errs, hits = [], 0
        for d in range(test_days, 0, -1):
            day0 = (end - timedelta(days=d)).timestamp()
            for half in range(12, 46):
                now = day0 + half * 1800
                for ts in songs.values():
                    i = bisect_left(ts, now)
                    if i < 4 or i >= len(ts):
                        continue
                    p = next_play(ts[:i], now)
                    if not p:
                        continue
                    actual = ts[i]
                    errs.append(abs(max(p[0], now) - actual) / 60)
                    hits += p[1] <= actual <= p[2]
        if len(errs) >= 50:
            out[st] = {"n": len(errs), "hit": round(100 * hits / len(errs)), "err_min": round(statistics.median(errs))}
    return out
