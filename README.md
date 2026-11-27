# Zdarta Płyta: powtarzalność utworów w polskich radiach

**[zdartaplyta.pl](https://zdartaplyta.pl)** sprawdza, jak często 17 ogólnopolskich stacji radiowych gra te same piosenki.
Zapisujemy każdy zagrany utwór i liczymy z ostatnich 30 dni m.in.:

- ile różnych piosenek gra stacja i z ilu tytułów składa się połowa tego, co leci,
- ile piosenek usłyszysz więcej niż raz, słuchając w pracy (np. 8–16),
- ile z tego, co leci w pracy, słyszałeś już w poprzednich dniach i ile piosenek leci codziennie,
- które piosenki wracają najczęściej i co ile,
- na którą stację przełączyć, żeby usłyszeć coś innego.

To repozytorium zawiera cały kod: pobieranie playlist, obliczenia i stronę. Kod jest jawny po to,
żeby każdy mógł sprawdzić, skąd biorą się liczby na stronie. Definicje są też opisane na samej stronie w części „Jak liczymy”.

## Jak to działa

1. **Pobieranie.** `scraper/odsluchane.py` pobiera playlisty 17 stacji z publicznego archiwum odsluchane.eu
   i zapisuje każde zagranie do bazy SQLite. Niezależnie `collector/` co minutę zapisuje, co „teraz gra” w każdej stacji.
2. **Porządkowanie tytułów.** `analysis/titles.py` i `title_notes.py` poprawiają zapis: apostrofy, wielkie litery,
   polskie znaki, zbędne dopiski typu „(Feat. X)”. Polskie tytuły zapisujemy jak zdanie; nazwy własne zostają
   wielką literą według listy w `titles.py` (słowa już sprawdzone: `analysis/sprawdzone_slowa.txt`). `analysis/songs.py` scala różne zapisy tej samej piosenki
   (także remiksy i wersje live) w jedną i usuwa wpisy, które nie są piosenkami, oraz podwójne wpisy archiwum.
3. **Obliczenia.** `analysis/stats.py` liczy statystyki z ostatnich 30 dni: ile różnych piosenek gra stacja,
   z ilu tytułów składa się połowa tego, co leci, co ile wracają przeboje, ile powtórek słychać w godzinach pracy.
   `analysis/extras.py` dokłada licznik świąteczny, „na co przełączyć” i udział polskich piosenek.
   `analysis/predict.py` przewiduje, kiedy piosenka poleci znowu, i sprawdza trafność tych przewidywań.
4. **Strona.** `site/index.html` to statyczna strona, która czyta wyliczone dane. `analysis/build_pages.py`
   tworzy z niej osobne strony stacji i obrazki podglądu linków.

Dokładne definicje wszystkich liczb są też na samej stronie, w części „Jak liczymy”.

## Źródło i ograniczenia

- Archiwum odsluchane.eu zwraca maksymalnie 8 godzin na zapytanie, więc doba to 3 bloki (0–8, 8–16, 16–24).
- Archiwum nadaje osobne `song_id` różnym zapisom tego samego utworu; scalamy je regułami z `analysis/songs.py`.
  Reguły nie wyłapią każdej literówki, więc część dubli może zostać.
- Luki w archiwum zaniżają liczby emisji, nigdy ich nie zawyżają.
- Statystyki liczą się na razie tylko z archiwum. Dane z własnego kolektora zbieramy równolegle.

## Licencja i podziękowania

- Kod: licencja MIT, zob. [LICENSE](LICENSE). Nie obejmuje ona czcionek, danych z playlist ani nazwy, logo i tekstów strony „Zdarta Płyta”.
- Czcionki [Big Shoulders Display](https://github.com/xotypeco/big_shoulders), [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk) i [Doto](https://github.com/oliverlalan/Doto): SIL Open Font License 1.1 (pliki `assets/fonts/OFL-*.txt`).
- Playlisty pochodzą z archiwum [odsluchane.eu](https://www.odsluchane.eu) oraz z publicznych informacji „teraz gra” stacji.
  Repozytorium nie zawiera tych danych (katalog `data/` jest wykluczony). Licencja MIT ich nie obejmuje.
  Jeśli uruchamiasz pobieranie u siebie, nie zwiększaj częstotliwości zapytań.
- Projekt niezależny, niepowiązany z żadną stacją radiową.
