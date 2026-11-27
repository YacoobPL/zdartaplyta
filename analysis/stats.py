"""Liczy statystyki powtarzalności z data/radio.db i zapisuje site/data.json.

Użycie:  python analysis/stats.py [--days 30]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extras  # noqa: E402
import predict  # noqa: E402
import songs as songs_mod  # noqa: E402
import titles  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "radio.db"
OUT = ROOT / "site" / "data.json"

SHIFT = (8, 16)  # „zmiana w pracy” 8:00–16:00, dni robocze
PRESETS = [(6, 14), (8, 16), (9, 17), (14, 22), (7, 9), (16, 18)]  # do wyboru na stronie
SONG_MIN = 3.5  # długość piosenki, gdy nie da się jej zmierzyć (za mało nocnych danych)


def song_minutes(plays):
    """Średni czas od piosenki do piosenki nocą (0:00–5:00), gdy stacje grają prawie bez słowa i reklam.

    Archiwum podaje godziny z dokładnością do minuty, więc liczymy średnią z wielu odstępów (2–7 minut),
    a nie pojedyncze piosenki. To jest „ile trwa piosenka razem z krótkim dżinglem”, osobno dla każdej stacji.
    """
    gaps = [(b[0] - a[0]).total_seconds() / 60 for a, b in zip(plays, plays[1:]) if a[0].hour < 5]
    gaps = [g for g in gaps if 2 <= g <= 7]
    if len(gaps) < 200:
        return SONG_MIN
    return round(min(4.5, max(2.8, sum(gaps) / len(gaps))), 2)


# nazwa wyświetlana, dopełniacz („słuchając …”), miejscownik („w …”)
GRAMMAR = {
    "rmf_fm": ("RMF FM", "RMF FM", "RMF FM"),
    "radio_zet": ("Radio ZET", "Radia ZET", "Radiu ZET"),
    "eska": ("Radio ESKA", "Radia ESKA", "Radiu ESKA"),
    "vox_fm": ("VOX FM", "VOX FM", "VOX FM"),
    "zlote_przeboje": ("Złote Przeboje", "Złotych Przebojów", "Złotych Przebojach"),
    "antyradio": ("Antyradio", "Antyradia", "Antyradiu"),
    "rmf_maxx": ("RMF MAXX", "RMF MAXX", "RMF MAXX"),
    "meloradio": ("Meloradio", "Meloradia", "Meloradiu"),
    "chillizet": ("ChilliZET", "ChilliZET", "ChilliZET"),
    "radio_plus": ("Radio Plus", "Radia Plus", "Radiu Plus"),
    "eska_rock": ("Eska Rock", "Eski Rock", "Esce Rock"),
    "rmf_classic": ("RMF Classic", "RMF Classic", "RMF Classic"),
    "kiss_fm": ("KISS FM", "KISS FM", "KISS FM"),
    "jedynka": ("Jedynka", "Jedynki", "Jedynce"),
    "trojka": ("Trójka", "Trójki", "Trójce"),
    "radio_357": ("Radio 357", "Radia 357", "Radiu 357"),
    "nowy_swiat": ("Radio Nowy Świat", "Radia Nowy Świat", "Radiu Nowy Świat"),
}


PLURAL_NAMES = {"zlote_przeboje"}  # „Złote Przeboje mają”, reszta „ma”


def _form(n, one, few, many):
    n = abs(int(n))
    if n == 1:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def headline(st, s, n_days):
    """Hasło stacji pisane dla zwykłego czytelnika.

    Pierwsze zdanie: ile różnych piosenek stacja gra w miesiącu. Drugie zależy od sytuacji:
    A  pętla           wszystkie piosenki zmieściłyby się w mniej niż dobie
    B  rotacja hitów   co najmniej 40% zagranych piosenek leciało już w poprzednich 24 h
    C  hit dnia        15–40% takich piosenek i największy hit co najmniej 2 razy dziennie
    D  reszta          w ciągu dnia mało co się powtarza
    """
    h = s["repertoire_hours"]
    u = s["unique"]
    rep = [v for v in s["repeat_by_hour"] if v is not None]
    r24 = round(sum(rep) / len(rep)) if rep else 0
    top_daily = round(s["top"][0]["plays"] / n_days) if s["top"] else 0
    n50 = s["rotation"]["50"]
    verb = "grają" if st in PLURAL_NAMES else "gra"
    if h < 24:
        tier, second = "A", f"Wszystkie zmieściłyby się w {h} {'godzinie' if h == 1 else 'godzinach'}."
    elif r24 >= 40:
        # połowa zagranych piosenek, a nie połowa czasu antenowego (stacje nadają też słowo i reklamy)
        tier, second = "B", f"Ale połowa tego, co leci, to wciąż te same {n50}."
    elif r24 >= 15 and top_daily >= 2:
        tier, second = "C", f"A największy hit i tak leci {top_daily} razy dziennie."
    else:
        tier, second = "D", "W ciągu dnia mało co się tu powtarza."
    return {
        "tier": tier,
        "pre": f"{s['name']} {verb} w miesiącu ",
        "em": f"{u} {_form(u, 'różną piosenkę', 'różne piosenki', 'różnych piosenek')}",
        "second": second,
        "repeat24": r24,
    }


def shift_stats(plays, songs, h0, h1):
    """Słuchanie w dni robocze od h0 do h1: ile piosenek, ile powtórzonych, najgorszy przypadek."""
    by_day = defaultdict(list)
    for t, s in plays:
        if t.weekday() < 5 and h0 <= t.hour < h1:
            by_day[t.date()].append(s)
    if not by_day:
        return None
    typical = statistics.median([len(v) for v in by_day.values()])
    kept = sorted(d for d, ss in by_day.items() if len(ss) >= 0.7 * typical)  # wyraźnie niepełne dni pomijamy
    days = []
    for d in kept:
        ss = by_day[d]
        c = Counter(ss)
        days.append({
            "songs": len(ss), "unique": len(c),
            "repeated_songs": sum(1 for v in c.values() if v > 1),
            "max_same": max(c.values()), "top_song": c.most_common(1)[0][0],
        })
    if not days:
        return None
    worst = Counter(x["top_song"] for x in days).most_common(1)[0][0]

    # Dzień po dniu: ta sama osoba słucha w tych godzinach co dzień roboczy. Ile z tego, co leci dziś,
    # leciało w tych godzinach w poprzedni dzień roboczy (po weekendzie: w piątek) i w 5 poprzednich,
    # oraz ile piosenek leci w nich w każdy z 5 dni roboczych z rzędu. Luki w danych przerywają ciąg.
    sets = {d: set(by_day[d]) for d in kept}
    prev_day, prev_week, every = [], [], []
    for i, d in enumerate(kept):
        ss = by_day[d]
        if i >= 1 and (d - kept[i - 1]).days <= 3:
            prev_day.append(sum(s in sets[kept[i - 1]] for s in ss) / len(ss))
        if i >= 5 and (d - kept[i - 5]).days <= 7:
            wk = set().union(*(sets[x] for x in kept[i - 5:i]))
            prev_week.append(sum(s in wk for s in ss) / len(ss))
        if i >= 4 and (d - kept[i - 4]).days <= 6:
            every.append(len(set.intersection(*(sets[x] for x in kept[i - 4:i + 1]))))
    month_cnt = Counter(s for t, s in plays if t.weekday() < 5 and h0 <= t.hour < h1)
    most_sid, most_n = month_cnt.most_common(1)[0]
    return {
        "hours": [h0, h1],
        "days": len(days),
        "avg_songs": round(statistics.mean(x["songs"] for x in days), 1),
        "avg_repeated_songs": round(statistics.mean(x["repeated_songs"] for x in days), 1),
        "avg_repeat_share": round(100 * statistics.mean((x["songs"] - x["unique"]) / x["songs"] for x in days), 1),
        "max_same": max(x["max_same"] for x in days),
        "pct_days_with_3plus": round(100 * sum(x["max_same"] >= 3 for x in days) / len(days)),
        "pct_days_with_2plus": round(100 * sum(x["max_same"] >= 2 for x in days) / len(days)),
        "typical_offender": {"artist": songs[worst][0], "title": songs[worst][1]},
        "month_top": {"artist": songs[most_sid][0], "title": songs[most_sid][1], "plays": most_n},
        "pct_known_prev_day": round(100 * statistics.mean(prev_day)) if prev_day else None,
        "pct_known_week": round(100 * statistics.mean(prev_week)) if prev_week else None,
        "songs_every_day": round(statistics.mean(every), 1) if every else None,
    }


def load(con, days):
    mx = con.execute("SELECT max(ts) FROM plays").fetchone()[0]
    # tylko pełne doby: dzisiejszy, niepełny dzień nie wchodzi do statystyk 30-dniowych
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    end = min(datetime.fromisoformat(mx).replace(hour=0, minute=0) + timedelta(days=1), today)
    # Gdy archiwum się spóźnia, ostatnia doba w bazie bywa prawie pusta (np. 2 emisje o północy).
    # Taka doba nie może być ostatnim dniem okresu: zaniżałaby średnie „na dobę”. Okres kończy się więc
    # na ostatniej dobie, która ma co najmniej 80% typowej liczby emisji z ostatnich dwóch tygodni.
    per_day = con.execute("SELECT substr(ts, 1, 10), count(*) FROM plays WHERE ts >= ? AND ts < ? GROUP BY 1",
                          (ts_key(end - timedelta(days=15)), ts_key(end))).fetchall()
    if per_day:
        typical = statistics.median(n for _, n in per_day)
        full = [d for d, n in per_day if n >= 0.8 * typical]
        if full:
            end = min(end, datetime.fromisoformat(max(full)) + timedelta(days=1))
    start = end - timedelta(days=days)
    # w bazie czas ma postać „RRRR-MM-DD GG:MM”, więc granice porównujemy w tej samej postaci
    # (z sekundami „… 00:00:00” emisja o 00:00 trafiałaby do poprzedniej doby)
    s0, e0 = ts_key(start), ts_key(end)
    raw = con.execute(
        "SELECT station, ts, song_id, artist, title FROM plays WHERE ts >= ? ORDER BY station, ts", (s0,),
    ).fetchall()
    # porządkowanie zapisów i scalanie wariantów tej samej piosenki (zob. songs.py): jedno id, jeden zapis
    merged = songs_mod.prepare(raw)
    return start, end, [r for r in merged if r[1] < e0], [r for r in merged if r[1] >= e0]


CHECKED_WORDS = ROOT / "analysis" / "sprawdzone_slowa.txt"
NEW_WORDS = ROOT / "data" / "nowe_slowa.txt"


def write_new_words_report():
    """Zapis zdaniowy polskich tytułów zamienia słowa na małe litery, poza nazwami własnymi z listy w titles.py.
    Nowe imię czy miasto spoza listy dostałoby małą literę, więc wypisujemy słowa, których jeszcze nikt nie
    sprawdził (nie ma ich w analysis/sprawdzone_slowa.txt), z przykładowym tytułem. Nazwy własne dopisz
    do PROPER w titles.py, resztę do sprawdzone_slowa.txt."""
    lines = CHECKED_WORDS.read_text(encoding="utf-8").splitlines() if CHECKED_WORDS.exists() else []
    checked = {x.strip() for x in lines if x.strip() and not x.startswith("#")}
    new = sorted((w, ex) for w, ex in titles.LOWERED.items() if w not in checked)
    NEW_WORDS.parent.mkdir(parents=True, exist_ok=True)
    NEW_WORDS.write_text(
        "".join(f"{w}\t{ex}\n" for w, ex in new) if new else "", encoding="utf-8")


def ts_key(t: datetime) -> str:
    return t.isoformat(sep=" ", timespec="minutes")


def median_or_none(xs):
    return round(statistics.median(xs), 1) if xs else None


def station_stats(plays, songs, n_days):
    """plays: lista (datetime, song_id) posortowana."""
    cnt = Counter(s for _, s in plays)
    total = len(plays)
    ranked = cnt.most_common()

    # odstępy między emisjami tego samego utworu (w godzinach)
    times = defaultdict(list)
    for t, s in plays:
        times[s].append(t)
    gaps = {s: [(b - a).total_seconds() / 3600 for a, b in zip(ts, ts[1:])] for s, ts in times.items()}

    top = []
    for s, c in ranked[:25]:
        hours = Counter(t.hour for t in times[s])
        top.append({
            "id": s,
            "artist": songs[s][0],
            "title": songs[s][1],
            "plays": c,
            "per_day": round(c / n_days, 1),
            "median_gap_h": median_or_none(gaps[s]),
            "hours": [hours.get(h, 0) for h in range(24)],
        })

    shift = shift_stats(plays, songs, *SHIFT)
    presets = {f"{h0}-{h1}": shift_stats(plays, songs, h0, h1) for h0, h1 in PRESETS}

    # powtórki wg godziny: % emisji w danej godzinie, które były już grane w poprzednich 24 h
    last_seen = {}
    rep_by_hour = [[0, 0] for _ in range(24)]
    first_t = plays[0][0] if plays else None
    for t, s in plays:
        if first_t and t - first_t < timedelta(hours=24):
            last_seen[s] = t
            continue
        prev = last_seen.get(s)
        rep_by_hour[t.hour][1] += 1
        if prev and t - prev <= timedelta(hours=24):
            rep_by_hour[t.hour][0] += 1
        last_seen[s] = t

    # koncentracja
    def share(n):
        return round(100 * sum(c for _, c in ranked[:n]) / total, 1) if total else 0

    rotation = {}
    acc, need = 0, [25, 50, 75, 90]
    for i, (_, c) in enumerate(ranked, 1):
        acc += c
        while need and acc * 100 >= need[0] * total:
            rotation[str(need.pop(0))] = i
    heavy = [s for s, c in ranked if c / n_days >= 3]  # ≥3 emisje dziennie średnio
    heavy_share = round(100 * sum(cnt[s] for s in heavy) / total, 1) if total else 0

    return {
        "plays": total,
        "plays_per_day": round(total / n_days, 1),
        "unique": len(cnt),
        "unique_share": round(100 * len(cnt) / total, 1) if total else 0,
        "top10_share": share(10),
        "top50_share": share(50),
        "heavy_rotation_songs": len(heavy),
        "heavy_rotation_share": heavy_share,
        "played_once": sum(1 for v in cnt.values() if v == 1),
        "rotation": rotation,
        "top": top,
        "shift": shift,
        "presets": presets,
        "song_min": song_minutes(plays),
        "repertoire_hours": round(len(cnt) * song_minutes(plays) / 60),
        # liczba różnych piosenek zależy od tego, ile muzyki stacja gra, więc do porównań między stacjami
        # służy miara niezależna od tej ilości
        "per1000": round(1000 * len(cnt) / total) if total else None,
        "repeat_by_hour": [round(100 * a / b, 1) if b else None for a, b in rep_by_hour],
        "daily": [],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args()

    con = sqlite3.connect(DB)
    names = dict(con.execute("SELECT slug, name FROM stations"))
    src_ids = dict(con.execute("SELECT slug, src_id FROM stations"))
    start, end, rows, today_rows = load(con, a.days)

    songs = {}
    per_station = defaultdict(list)
    for st, ts, sid, artist, title in rows:
        t = datetime.fromisoformat(ts)
        per_station[st].append((t, sid))
        songs[sid] = (artist, title)

    stations = {}
    for st, plays in per_station.items():
        days_present = len({t.date() for t, _ in plays})
        s = station_stats(plays, songs, days_present)
        s["name"], s["gen"], s["loc"] = GRAMMAR.get(st, (names.get(st, st),) * 3)
        s["src_id"] = src_ids.get(st)
        s["head"] = headline(st, s, days_present)  # „N razy dziennie”: przez dni z danymi, jak plays_per_day
        s["days"] = days_present
        dc = Counter(t.date() for t, _ in plays)
        s["daily"] = [dc.get((start + timedelta(days=i)).date(), 0) for i in range(a.days)]
        stations[st] = s

    # rankingi okienkowe: 24 h i 7 dni kroczące (z dzisiejszymi danymi), 30 dni = pełne doby
    all_by_station = defaultdict(list)
    for st, ts, sid, artist, title in rows + today_rows:
        all_by_station[st].append((datetime.fromisoformat(ts), sid))
        songs.setdefault(sid, (artist, title))
    for st, plays in all_by_station.items():
        if st not in stations:
            continue
        plays.sort()
        latest = plays[-1][0]
        times = defaultdict(list)
        for t, sid in plays:
            if t >= latest - timedelta(days=30):
                times[sid].append(t)

        def med_gap(sid):
            ts_ = times.get(sid, [])
            g = [(b - a).total_seconds() / 3600 for a, b in zip(ts_, ts_[1:])]
            return median_or_none(g)

        first_play = {}
        for t, sid in plays:
            first_play.setdefault(sid, t)
        ranks = {}
        for key, cond, span in (
            ("24h", lambda t: t > latest - timedelta(hours=24), timedelta(hours=24)),
            ("7d", lambda t: t > latest - timedelta(days=7), timedelta(days=7)),
            ("30d", lambda t: start <= t < end, None),
        ):
            c = Counter(sid for t, sid in plays if cond(t))
            # w ile dni okresu piosenka poleciała choć raz: 30 dni = doby kalendarzowe,
            # 7 dni = kolejne 24 godziny liczone wstecz od ostatniego zapisu (tak jak sam ranking)
            day_of = (lambda t: t.date()) if key == "30d" else (lambda t: int((latest - t) / timedelta(hours=24)))
            on_days = defaultdict(set)
            if key != "24h":
                for t, sid in plays:
                    if cond(t):
                        on_days[sid].add(day_of(t))
            ranks[key] = [
                {"artist": songs[sid][0], "title": songs[sid][1], "plays": n, "gap_h": med_gap(sid),
                 "days": len(on_days[sid]) if key != "24h" else None}
                for sid, n in c.most_common(20)
            ]
            if span is None:
                continue  # na poprzednie 30 dni nie ma danych w oknie
            # poprzedni, taki sam okres: liczba emisji i miejsce (remisy dzielą miejsce)
            prev = Counter(sid for t, sid in plays if latest - 2 * span < t <= latest - span)
            prev_sorted = sorted(prev.values(), reverse=True)
            for row, (sid, n) in zip(ranks[key], c.most_common(20)):
                pn = prev.get(sid, 0)
                row["prev"] = pn
                row["prev_pos"] = 1 + sum(1 for v in prev_sorted if v > pn) if pn else None
                # nowość: pierwsza emisja w danych przypada na bieżący tydzień, a utwór jest już w stałej rotacji
                row["new"] = bool(key == "7d" and n >= 7 and first_play[sid] > latest - span)
        stations[st]["ranks"] = ranks
        last_play = {}
        for t, sid in plays:
            last_play[sid] = t
        # kiedy piosenka poleci znowu (zob. predict.py), liczone na chwilę ostatniego zapisu z tej stacji
        c7 = Counter(sid for t, sid in plays if t > latest - timedelta(days=7))
        stamps = defaultdict(list)
        for t, sid in plays:
            stamps[sid].append(t.timestamp())
        nxt = []
        for sid, n in c7.most_common():
            if n < predict.MIN_PLAYS_7D:
                break
            p = predict.next_play(stamps[sid], latest.timestamp())
            if not p:
                continue
            at, lo, hi = (ts_key(datetime.fromtimestamp(x)) for x in p)
            nxt.append({
                "artist": songs[sid][0], "title": songs[sid][1],
                "last_ts": ts_key(last_play[sid]), "at": at, "lo": lo, "hi": hi, "gap_h": med_gap(sid),
            })
        stations[st]["next"] = nxt
        stations[st]["ranks_until"] = latest.isoformat(sep=" ", timespec="minutes")

    # ranking ogólnopolski: suma emisji ze wszystkich stacji (warianty zapisu są już scalone w load())
    total_cnt = Counter(sid for _, _, sid, _, _ in rows)
    on_stations = defaultdict(set)
    per_song_station = defaultdict(Counter)
    for st, _, sid, _, _ in rows:
        on_stations[sid].add(st)
        per_song_station[sid][st] += 1
    national = [
        {
            "id": sid,
            "artist": songs[sid][0],
            "title": songs[sid][1],
            "plays": c,
            "stations": len(on_stations[sid]),
            "by_station": dict(per_song_station[sid].most_common()),
        }
        for sid, c in total_cnt.most_common(30)
    ]

    # dzisiaj (niepełny dzień) i trzy poprzednie doby: ile razy każdy utwór poleciał danego dnia
    def day_summary(day_rows):
        tmp = defaultdict(list)
        for st, ts, sid, artist, title in day_rows:
            tmp[st].append((ts, sid, artist, title))
        res = {}
        for st, lst in tmp.items():
            c = Counter(x[1] for x in lst)
            names_ = {x[1]: (x[2], x[3]) for x in lst}
            times_ = defaultdict(list)
            for ts, sid, _, _ in lst:
                times_[sid].append(ts[11:16])
            last_ts = {sid: ts for ts, sid, _, _ in lst}
            res[st] = {
                "plays": len(lst),
                "last": lst[-1][0][11:16],
                "last_ts": lst[-1][0],
                "now": {"artist": lst[-1][2], "title": lst[-1][3]},
                "repeated": [
                    {"id": sid, "artist": names_[sid][0], "title": names_[sid][1], "plays": n, "times": times_[sid],
                     "last_ts": last_ts[sid]}
                    # przy remisie wyżej ta, która poleciała później (świeższa w pamięci słuchacza)
                    for sid, n in sorted(c.items(), key=lambda kv: (-kv[1], -int(last_ts[kv[0]][11:13] + last_ts[kv[0]][14:16])))[:8]
                    if n > 1
                ],
            }
        return res

    today = day_summary(today_rows)
    recent = [{"date": end.date().isoformat(), "stations": today}]
    for back in (1, 2, 3):
        d0, d1 = ts_key(end - timedelta(days=back)), ts_key(end - timedelta(days=back - 1))
        recent.append({
            "date": (end - timedelta(days=back)).date().isoformat(),
            "stations": day_summary([r for r in rows if d0 <= r[1] < d1]),
        })

    # Ten sam hit dzień po dniu: piosenka, która w tych czterech dniach leciała w najwięcej z nich (przy remisie:
    # częściej), i godziny jej zagrań w każdym dniu. Na stronie: cztery paski jeden pod drugim.
    windows = [today_rows] + [
        [r for r in rows if ts_key(end - timedelta(days=b)) <= r[1] < ts_key(end - timedelta(days=b - 1))] for b in (1, 2, 3)
    ]
    hit_times = defaultdict(lambda: [defaultdict(list) for _ in windows])
    hit_names, has_data = {}, defaultdict(set)
    for i, w in enumerate(windows):
        for st, ts, sid, artist, title in w:
            hit_times[st][i][sid].append(ts[11:16])
            hit_names[sid] = (artist, title)
            has_data[st].add(i)
    # Od północy do 6:00 „dziś” to kilka piosenek: liczone w wyborze dawałoby „dzień więcej” temu, co akurat
    # poleciało po północy. Wtedy wybieramy z trzech pełnych dób (dzisiejszy pasek i tak jest na stronie).
    night = datetime.now().hour < 6
    for st, per_day in hit_times.items():
        if st not in stations:
            continue
        ranked = per_day[1:] if night else per_day
        tot, tot_all = Counter(), Counter()
        for i, dd in enumerate(per_day):
            for sid, tl in dd.items():
                tot_all[sid] += len(tl)
                if not night or i > 0:
                    tot[sid] += len(tl)
        def strips(sid):
            return {
                "artist": hit_names[sid][0], "title": hit_names[sid][1],
                "days": [{"date": recent[i]["date"], "times": per_day[i].get(sid, []) if i in has_data[st] else None}
                         for i in range(len(windows))],
            }
        sid = max(tot_all, key=lambda k: (sum(1 for dd in ranked if k in dd), tot[k], tot_all[k]))
        stations[st]["hit_days"] = strips(sid)
        # Ta sama piosenka co w nagłówku „Godzina po godzinie” (najczęstsza danego dnia), osobno dla każdego dnia,
        # żeby strona pokazała dzień po dniu właśnie ją. hit_days zostaje na wypadek, gdy ta nie wracała w innych dniach.
        stations[st]["hit_days_for"] = {
            rd["date"]: strips(rd["stations"][st]["repeated"][0]["id"])
            for rd in recent if rd["stations"].get(st, {}).get("repeated")
        }

    # dodatkowe zestawienia: wspólne piosenki między stacjami, polskie piosenki w dzień i w nocy, trafność przewidywań
    sw, pl, acc = extras.switch(rows), extras.polish(rows), predict.accuracy(rows + today_rows, end)
    for st in stations:
        stations[st]["switch"] = sw.get(st, [])
        stations[st]["polish"] = pl.get(st)
        stations[st]["pred_acc"] = acc.get(st)
    # licznik świąteczny: cały sezon (od 1 października), więc bierzemy dane prosto z bazy – okno 30 dni by je ucinało
    season0 = extras.xmas_season_start(datetime.now())
    xmas = None
    if season0:
        season_rows = songs_mod.prepare(con.execute(
            "SELECT station, ts, song_id, artist, title FROM plays WHERE ts >= ?", (ts_key(season0),)).fetchall())
        season_rows.sort(key=lambda r: r[1])
        data_start = con.execute("SELECT min(ts) FROM plays").fetchone()[0]
        xmas = extras.xmas(season_rows, datetime.now(), data_start)

    write_new_words_report()

    out = {
        "generated": datetime.now().isoformat(timespec="minutes"),
        "period": {"from": start.date().isoformat(), "to": (end - timedelta(days=1)).date().isoformat(), "days": a.days},
        "source": "odsluchane.eu (archiwum playlist)",
        "shift_hours": SHIFT,
        "stations": dict(sorted(stations.items(), key=lambda kv: -kv[1]["top10_share"])),
        "national_top": national,
        "today": {"date": end.date().isoformat(), "stations": today},
        "recent": recent,
        "xmas": xmas,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # zapis przez plik tymczasowy: serwer WWW nigdy nie poda połowy pliku
    tmp = OUT.with_name("." + OUT.name + ".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)

    print(f"Okres {out['period']}, {len(rows)} emisji, {len(stations)} stacji -> {OUT}")
    print(f"{'stacja':18s} {'emisji':>7s} {'/dzień':>7s} {'unik.':>6s} {'top10%':>7s} {'heavy':>6s} {'heavy%':>7s} {'zmiana: powt.':>14s} {'max':>4s}")
    for st, s in out["stations"].items():
        sh = s["shift"] or {}
        print(
            f"{s['name']:18s} {s['plays']:7d} {s['plays_per_day']:7.1f} {s['unique']:6d} {s['top10_share']:7.1f} "
            f"{s['heavy_rotation_songs']:6d} {s['heavy_rotation_share']:7.1f} {sh.get('avg_repeated_songs', '-'):>14} {sh.get('max_same', '-'):>4}"
        )
    print("\nNajczęściej grane w Polsce:")
    for x in national[:10]:
        print(f"  {x['plays']:4d}  {x['artist']} - {x['title']}  ({x['stations']} stacji)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    main()
