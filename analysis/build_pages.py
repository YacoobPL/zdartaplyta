"""Buduje osobne strony stacji (site/<stacja>/index.html) i obrazki podglądu linków (site/og/*.png).

Użycie:  python analysis/build_pages.py [--site-url https://twoja-domena.pl/]

Podgląd linku na Facebooku/Messengerze wymaga ABSOLUTNEGO adresu obrazka, więc przed publikacją
podaj --site-url (albo zmienną środowiskową SITE_URL). Bez niego adresy są względne (działa lokalnie).
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
FONTS = ROOT / "assets" / "fonts"
DISPLAY, TEXT = "BigShouldersDisplay.ttf", "SchibstedGrotesk.ttf"  # te same kroje co na stronie
W, H = 1200, 630

PANEL, INK, GLASS, NEEDLE = "#f7f7f5", "#1c1d21", "#f4f2ea", "#d6211c"
LCD_BG, LCD, LCD_DIM = "#16120c", "#ffb23e", "#c98a2e"


def font(name: str, size: int, weight: int, width: int | None = None):
    f = ImageFont.truetype(str(FONTS / name), size)
    axes = {"Weight": weight}
    if width is not None:
        axes["Width"] = width
    av = f.get_variation_axes()
    names = [str(a["name"].decode() if isinstance(a["name"], bytes) else a["name"]) for a in av]
    f.set_variation_by_axes([axes.get(n, a["default"]) for n, a in zip(names, av)])
    return f


def write_atomic(path: Path, text: str) -> None:
    """Zapis przez plik tymczasowy: serwer WWW nigdy nie poda połowy pliku."""
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def plural(n: int, one: str, few: str, many: str) -> str:
    n10, n100 = n % 10, n % 100
    if n == 1:
        return one
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return few
    return many


def headline(st: dict) -> str:
    h = st["head"]
    return f"{h['pre']}{h['em']}. {h['second']}"


def wrap(draw, text, fnt, max_w):
    lines, line = [], ""
    for w in text.split(" "):
        test = f"{line} {w}".strip()
        if draw.textlength(test, font=fnt) > max_w and line:
            lines.append(line)
            line = w
        else:
            line = test
    lines.append(line)
    return lines


def og_image(st: dict, order: list[str], slug: str, out: Path):
    img = Image.new("RGB", (W, H), PANEL)
    d = ImageDraw.Draw(img)
    # obudowa radia z wyświetlaczem
    d.rounded_rectangle((48, 44, W - 48, 250), radius=16, fill=INK)
    d.rounded_rectangle((66, 62, W - 66, 158), radius=6, fill=LCD_BG)
    d.text((88, 74), st["name"].upper(), font=font("Doto.ttf", 30, 900), fill=LCD_DIM)
    N = st["rotation"]["50"]
    d.text((88, 104), f"CO DRUGA PIOSENKA: JEDNA Z {N}", font=font("Doto.ttf", 40, 900), fill=LCD)
    # skala tunera
    d.rounded_rectangle((66, 170, W - 66, 232), radius=4, fill=GLASS)
    ns = [x["rotation"]["50"] for x in order_data(order)]
    lmax, lmin = math.log(max(ns)), math.log(min(ns))
    x0, x1 = 96, W - 96
    for i, k in enumerate(order):
        x = x0 + (x1 - x0) * i / (len(order) - 1)
        rep = (lmax - math.log(STATIONS[k]["rotation"]["50"])) / (lmax - lmin)
        h = 6 + rep * 36
        d.rectangle((x - 2, 222 - h, x + 1, 222), fill=NEEDLE if k == slug else "#2b2b2a")
    xi = x0 + (x1 - x0) * order.index(slug) / (len(order) - 1)
    d.rectangle((xi - 2, 170, xi + 1, 232), fill=NEEDLE)
    # nagłówek
    # nagłówek: dwa zdania, każde w swoim wierszu; liczba godzin na czerwono
    h = st["head"]
    first, second = f"{h['pre']}{h['em']}.", h["second"]
    size = 78
    while size > 40:
        f = font(DISPLAY, size, 800)
        if max(d.textlength(first, font=f), d.textlength(second, font=f)) <= W - 120:
            break
        size -= 2
    y = 290
    x = 60
    for part, color in ((h["pre"], INK), (h["em"], NEEDLE), (".", INK)):
        d.text((x, y), part, font=f, fill=color)
        x += d.textlength(part, font=f)
    y += int(size * 1.12)
    d.text((60, y), second, font=f, fill=INK)
    y += int(size * 1.12)
    sub = f"Co druga piosenka, którą tu usłyszysz, to jedna z {N} najczęściej granych."
    if st["head"]["tier"] == "B":  # tu „co druga piosenka” jest już w haśle, więc pod spodem idzie inna obserwacja (jak na stronie)
        r24 = st["head"]["repeat24"]
        part = "Ponad połowa" if r24 >= 55 else "Mniej więcej połowa" if r24 >= 45 else f"{r24}%"
        sub = f"{part} piosenek, które tu lecą, była już grana w ciągu poprzedniej doby."
    ssize = 30
    while ssize > 22 and d.textlength(sub, font=font(TEXT, ssize, 400)) > W - 120:
        ssize -= 1
    d.text((60, y + 14), sub, font=font(TEXT, ssize, 400), fill="#44474d")
    bf = font(DISPLAY, 36, 900)
    top, bottom = d.textbbox((0, H - 62), "Zdarta", font=bf)[1::2]
    mark = round((bottom - top) * 1.25)
    draw_mark(img, 60, (top + bottom) / 2, mark)
    x = 60 + mark + 9
    d.text((x, H - 62), "Zdarta Płyta", font=bf, fill=INK)
    d.text((x + d.textlength("Zdarta Płyta", font=bf) + 24, H - 58), "Sprawdź swoje radio", font=font(TEXT, 26, 400), fill="#5c6068")
    tmp = out.with_name("." + out.name + ".tmp")
    img.save(tmp, format="PNG", optimize=True)
    tmp.replace(out)


def mix(a: str, b: str, t: float) -> tuple[int, int, int]:
    """Kolor a z domieszką b w proporcji t (0 = sam a, 1 = sam b)."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def mark_image(size: int, disc: str = INK, bg: str = PANEL, red: str = NEEDLE, groove: bool = True) -> Image.Image:
    """Znak serwisu (płyta z rowkiem zapętlonym w strzałkę „powtórz”, jak w logo na stronie).
    Geometria w jednostkach viewBox 0 0 32 32, tak jak SVG na stronie. Rysowany 8 razy większy
    i zmniejszany, bo Pillow nie wygładza krawędzi. groove=False: wersja uproszczona do małych ikon."""
    S = 8
    big = size * S
    k = big / 32
    m = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    md = ImageDraw.Draw(m)

    def circ(r, **kw):
        md.ellipse((16 * k - r * k, 16 * k - r * k, 16 * k + r * k, 16 * k + r * k), **kw)

    circ(15.5, fill=disc)
    if groove:
        w = max(1, round(0.8 * k))
        rr = 13.2 + 0.4
        md.ellipse((16 * k - rr * k, 16 * k - rr * k, 16 * k + rr * k, 16 * k + rr * k), outline=mix(disc, bg, 0.3), width=w)
    r, sw = (9.8, 2.4) if groove else (10.2, 2.6)
    a0, a1 = 22, 318  # kąty od godziny 12, zgodnie z ruchem wskazówek (płyta kręci się w prawo)
    ro = r + sw / 2  # Pillow rysuje grubość łuku do środka ramki
    md.arc((16 * k - ro * k, 16 * k - ro * k, 16 * k + ro * k, 16 * k + ro * k), a0 - 90, a1 - 90, fill=bg, width=round(sw * k))
    sx, sy = 16 + r * math.sin(math.radians(a0)), 16 - r * math.cos(math.radians(a0))
    md.ellipse(((sx - sw / 2) * k, (sy - sw / 2) * k, (sx + sw / 2) * k, (sy + sw / 2) * k), fill=bg)  # zaokrąglony początek rowka
    th = math.radians(a1)
    ex, ey = 16 + r * math.sin(th), 16 - r * math.cos(th)
    tx, ty = math.cos(th), math.sin(th)
    nx, ny = -ty, tx
    head, hw = 3.3, 2.8
    md.polygon([((ex + head * tx) * k, (ey + head * ty) * k), ((ex + hw * nx) * k, (ey + hw * ny) * k), ((ex - hw * nx) * k, (ey - hw * ny) * k)], fill=bg)
    circ(4.2 if groove else 4.6, fill=red)
    circ(1.2 if groove else 1.3, fill=bg)
    return m.resize((size, size), Image.Resampling.LANCZOS)


def draw_mark(img: Image.Image, x: int, cy: float, size: int) -> None:
    """Wkleja znak serwisu: lewa krawędź x, środek w pionie cy."""
    m = mark_image(size)
    img.paste(m, (int(x), int(cy - size / 2)), m)


def order_data(order):
    return [STATIONS[k] for k in order]


def page(template: str, slug: str | None, st: dict | None, site_url: str) -> str:
    depth_base = "../" if slug else ""
    img = f"og/{slug or 'index'}.png"
    page_path = f"{slug.replace('_', '-')}/" if slug else ""
    n = len(STATIONS) or 17
    if st:
        N = st["rotation"]["50"]
        title = headline(st).rstrip(".") + " | Zdarta Płyta"
        # opis ma być zrozumiały dla kogoś, kto widzi link pierwszy raz i nie zna serwisu
        desc = (f"{st['name']}: co druga piosenka to jedna z {N} najczęściej granych. "
                f"Zdarta Płyta liczy, jak często {n} polskich stacji gra te same piosenki. Sprawdź swoje radio.")
    else:
        title = "Zdarta Płyta: ile razy radio gra to samo"
        desc = (f"Sprawdź, ile różnych piosenek gra Twoja stacja i jak często leci to samo. "
                f"{n} ogólnopolskich stacji, każda zagrana piosenka z ostatnich 30 dni, dane odświeżane co 15 minut.")
    abs_img = (site_url + img) if site_url else (depth_base + img)
    meta = "\n".join(x for x in [
        f'<meta name="description" content="{html.escape(desc)}">',
        f'<link rel="canonical" href="{site_url + page_path}">' if site_url else "",
        '<meta property="og:site_name" content="Zdarta Płyta">',
        '<meta property="og:locale" content="pl_PL">',
        f'<meta property="og:title" content="{html.escape(title)}">',
        f'<meta property="og:description" content="{html.escape(desc)}">',
        f'<meta property="og:image" content="{abs_img}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:url" content="{site_url + page_path}">' if site_url else "",
        '<meta name="twitter:card" content="summary_large_image">',
    ] if x)
    out = re.sub(r"<!--META-->.*?<!--/META-->", f"<!--META-->\n{meta}\n<!--/META-->", template, flags=re.S)
    out = re.sub(r"<title>.*?</title>", lambda m: f"<title>{html.escape(title)}</title>", out, count=1, flags=re.S)
    if slug:
        out = out.replace("<!--BASE-->", f'<base href="../"><script>window.DEFAULT_STATION = "{slug}";</script>')
    return out


STATIONS: dict = {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", ""))
    a = ap.parse_args()
    site_url = a.site_url.rstrip("/") + "/" if a.site_url else ""

    data = json.loads((SITE / "data.json").read_text(encoding="utf-8"))
    STATIONS.update(data["stations"])
    by_rot = sorted(STATIONS, key=lambda k: STATIONS[k]["rotation"]["50"])
    order = list(reversed(by_rot))  # od różnorodnej do powtarzalnej, jak na stronie

    (SITE / "og").mkdir(exist_ok=True)
    for k in STATIONS:
        og_image(STATIONS[k], order, k, SITE / "og" / f"{k}.png")
    og_image(STATIONS[by_rot[0]], order, by_rot[0], SITE / "og" / "index.png")

    template = (SITE / "index.html").read_text(encoding="utf-8")
    for k in STATIONS:
        d = SITE / k.replace("_", "-")
        d.mkdir(exist_ok=True)
        write_atomic(d / "index.html", page(template, k, STATIONS[k], site_url))
    # strona główna: tylko odśwież metadane (szablon zostaje ten sam)
    write_atomic(SITE / "index.html", page(template, None, None, site_url))
    # mapa strony dla wyszukiwarek: wymaga adresów absolutnych, więc tylko z --site-url
    if site_url:
        day = data["generated"][:10]
        urls = [site_url] + [site_url + k.replace("_", "-") + "/" for k in sorted(STATIONS)]
        write_atomic(SITE / "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                     + "".join(f"  <url><loc>{u}</loc><lastmod>{day}</lastmod></url>\n" for u in urls)
                     + "</urlset>\n")
        write_atomic(SITE / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {site_url}sitemap.xml\n")
    print(f"{len(STATIONS)} stron stacji i {len(STATIONS) + 1} obrazków podglądu" + ("" if site_url else " (adresy względne: podaj --site-url przed publikacją)"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    main()
