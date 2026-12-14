"""
VQD Gallery Generator
Generates year-indexed HTML galleries from the archive,
replicating the localhost directory display from the original
vigipirate.schloss-post.com presentation.

Usage:
    python vqd_gallery.py                    # generate all years
    python vqd_gallery.py --year 2015        # specific year
    python vqd_gallery.py --archive /path    # custom archive dir
    python vqd_gallery.py --serve            # serve on 127.0.0.1:8000 only
"""

import os
import sys
import json
import argparse
import urllib.parse
import random
import base64
import functools
import html as htmllib
import http.server
import webbrowser
from pathlib import Path
from datetime import datetime

BASE_DIR    = Path(__file__).parent
ARCHIVE_DIR = BASE_DIR / "archive"


def list_robots(archive_dir: Path) -> list:
    if not archive_dir.exists():
        return []
    return sorted(d.name for d in archive_dir.iterdir()
                  if d.is_dir() and d.name not in ("logs", "gallery"))


def list_years(archive_dir: Path) -> list:
    return sorted({int(d.name) for r in list_robots(archive_dir)
                   for d in (archive_dir / r).iterdir()
                   if d.is_dir() and d.name.isdigit()})


def read_metadata(folder: Path) -> dict:
    """metadata.txt -> {filename: (time, engine, query, image_url, page_url)}"""
    meta, f = {}, folder / "metadata.txt"
    if f.exists():
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            c = line.split(" | ")
            if len(c) >= 5:
                c += [""] * (7 - len(c))
                meta[c[1]] = (c[0], c[2], c[3], c[4], c[5])
    return meta

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

YEAR_TITLES = {
    2014: "2014: La Salida — guarimbas / Leopoldo Lopez detained",
    2015: "2015: Parliamentary elections / economic crisis / Inflacion",
    2016: "2016: Recall referendum / Luisa Ortega Diaz breaks / Cartel de los Soles",
    2017: "2017: Constituent Assembly / Guarimberos / mass repression",
    2018: "2018: Presidential elections / Tareck El Aissami sanctions / migration crisis",
    2019: "2019: Guaidó parallel government / DGCIM detentions / ONU report",
    2020: "2020: Pandemic / legislative elections / diaspora / presos politicos",
    2021: "2021: Maria Corina Machado rises / PDVSA corruption / narcotrafico",
    2022: "2022: Inhabilitaciones / torturas / Amnistia Internacional",
    2023: "2023: Primarias oposicion / Maria Corina Machado wins",
    2024: "2024: Presidential election fraud / 2000+ detained / Edmundo Gonzalez exilio",
    2025: "2025: Maduro inauguration / continued repression / diaspora resistance",
}

CSS = """
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
    background: #111;
    color: #ccc;
    font-family: 'Courier New', monospace;
    font-size: 12px;
}
header {
    padding: 20px 24px 12px;
    border-bottom: 1px solid #2a2a2a;
}
.logo {
    color: #f5a623;
    font-size: 18px;
    font-weight: bold;
    letter-spacing: 2px;
}
.subtitle {
    color: #555;
    margin-top: 4px;
    font-size: 11px;
    letter-spacing: 1px;
}
nav {
    padding: 10px 24px;
    border-bottom: 1px solid #1a1a1a;
}
nav a {
    color: #555;
    text-decoration: none;
    margin-right: 16px;
    font-size: 11px;
    letter-spacing: 1px;
}
nav a:hover, nav a.active { color: #f5a623; }
.year-title {
    padding: 16px 24px 8px;
    color: #f5a623;
    font-size: 13px;
    letter-spacing: 2px;
    border-bottom: 1px solid #1a1a1a;
    margin-bottom: 12px;
}
.stats {
    padding: 4px 24px 12px;
    color: #444;
    font-size: 10px;
}
.grid {
    display: flex;
    flex-wrap: wrap;
    padding: 8px 16px;
    gap: 4px;
}
.thumb {
    width: 120px;
    height: 90px;
    overflow: hidden;
    background: #1a1a1a;
    cursor: pointer;
    border: 1px solid #222;
    position: relative;
}
.thumb img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    opacity: 0.85;
    transition: opacity 0.2s;
}
.thumb:hover img { opacity: 1; }
.thumb .meta {
    display: none;
    position: absolute;
    bottom: 0; left: 0; right: 0;
    background: rgba(0,0,0,0.85);
    padding: 3px 4px;
    font-size: 9px;
    color: #aaa;
}
.thumb:hover .meta { display: block; }
footer {
    padding: 20px 24px;
    border-top: 1px solid #1a1a1a;
    color: #333;
    font-size: 10px;
    margin-top: 20px;
}
footer a { color: #444; }
.index-grid {
    display: flex;
    flex-wrap: wrap;
    gap: 20px;
    padding: 20px 24px;
}
.year-card {
    border: 1px solid #2a2a2a;
    padding: 16px;
    width: 200px;
    cursor: pointer;
    text-decoration: none;
    display: block;
    color: #ccc;
}
.year-card:hover { border-color: #f5a623; }
.year-card .year-num {
    font-size: 24px;
    color: #f5a623;
    font-weight: bold;
}
.year-card .year-count {
    font-size: 10px;
    color: #555;
    margin-top: 4px;
}
.year-card .year-label {
    font-size: 10px;
    color: #888;
    margin-top: 6px;
    line-height: 1.4;
}
"""


def collect_images(archive_dir: Path, year: int):
    """Collect all images for a given year across both robots."""
    images = []
    for robot in list_robots(archive_dir):
        year_dir = archive_dir / robot / str(year)
        if not year_dir.exists():
            continue
        meta = read_metadata(year_dir)
        for f in sorted(year_dir.iterdir()):
            if f.suffix.lower() not in IMAGE_EXT:
                continue
            when, engine, query, url, page = meta.get(f.name, ("", "?", "", "", ""))
            images.append({"path": f, "robot": robot, "source_engine": engine,
                           "source_page_url": page or url, "query": query,
                           "collected_at": when})
    random.shuffle(images)
    return images


def image_to_data_uri(path: Path) -> str:
    """Convert image to base64 data URI for self-contained HTML."""
    try:
        ext = path.suffix.lower()
        mime = {
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".png": "image/png", ".gif": "image/gif",
            ".webp": "image/webp",
        }.get(ext, "image/jpeg")
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        return f"data:{mime};base64,{data}"
    except Exception:
        return ""


def generate_year_page(archive_dir: Path, year: int,
                        output_dir: Path, embed_images=False) -> Path:
    images = collect_images(archive_dir, year)
    title = YEAR_TITLES.get(year, str(year))

    # Build thumbnail items
    thumbs_html = ""
    for img in images:
        if embed_images:
            src = image_to_data_uri(img["path"])
        else:
            # Use relative path from gallery dir
            try:
                rel = os.path.relpath(img["path"], output_dir)
                src = rel.replace("\\", "/")
            except ValueError:
                src = str(img["path"])

        source_label = img["source_engine"]
        domain = ""
        if img["source_page_url"]:
            try:
                from urllib.parse import urlparse
                domain = urlparse(img["source_page_url"]).netloc[:30]
            except Exception:
                pass

        thumbs_html += f"""
        <div class="thumb">
            <img src="{urllib.parse.quote(src, safe='/:;,=+')}" alt="" loading="lazy">
            <div class="meta">{htmllib.escape(source_label)} · {htmllib.escape(domain)}</div>
        </div>"""

    # Year nav
    years = list_years(archive_dir)
    nav_links = '<a href="index.html">INDEX</a> '
    for y in years:
        cls = 'class="active"' if y == year else ""
        nav_links += f'<a href="{y}.html" {cls}>{y}</a> '

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VIGIPIRATE | {year}</title>
<style>{CSS}</style>
</head>
<body>
<header>
  <div class="logo">▲ VIGIPIRATE CUADCOPTER DRONE</div>
  <div class="subtitle">LEVEL II : SEARCH &amp;&amp; CRAWLER · Miyö Van Stenis · 2015–2026</div>
</header>
<nav>{nav_links}</nav>
<div class="year-title">{title}</div>
<div class="stats">{len(images)} images · {' + '.join(list_robots(archive_dir))} · generated {datetime.now().strftime("%Y-%m-%d")}</div>
<div class="grid">{thumbs_html}</div>
<script>
// a new order on every reload, as in the 2015 directory display
const g = document.querySelector(".grid");
for (let i = g.children.length; i > 0; i--) g.appendChild(g.children[Math.floor(Math.random() * i)]);
</script>
<footer>
  VIGIPIRATE CUADCOPTER DRONE PROJECT · Miyö Van Stenis ·
  <a href="http://miyovanstenis.com/blog/vigipirate-cuadcopter-drone-project/">miyovanstenis.com</a>
</footer>
</body>
</html>"""

    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / f"{year}.html"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html)
    return out_file


def generate_index(archive_dir: Path, output_dir: Path) -> Path:
    """Generate the main index page with year cards."""
    year_cards = ""
    all_years = {}
    for robot in list_robots(archive_dir):
        for yd in (archive_dir / robot).iterdir():
            if not yd.is_dir() or not yd.name.isdigit():
                continue
            imgs = len([f for f in yd.iterdir() if f.suffix.lower() in IMAGE_EXT])
            all_years[int(yd.name)] = all_years.get(int(yd.name), 0) + imgs

    for year in sorted(all_years):
        count = all_years[year]
        label = YEAR_TITLES.get(year, "")
        year_cards += f"""
        <a class="year-card" href="{year}.html">
            <div class="year-num">{year}</div>
            <div class="year-count">{count} images</div>
            <div class="year-label">{label}</div>
        </a>"""

    total = sum(all_years.values())

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VIGIPIRATE CUADCOPTER DRONE PROJECT | SEARCH &amp;&amp; CRAWLER</title>
<style>{CSS}</style>
</head>
<body>
<header>
  <div class="logo">▲ VIGIPIRATE CUADCOPTER DRONE</div>
  <div class="subtitle">LEVEL II : SEARCH &amp;&amp; CRAWLER · Miyö Van Stenis · 2015–2026</div>
</header>
<nav><a href="index.html" class="active">INDEX</a></nav>
<div class="year-title">LOCALHOST DIRECTORY — {total} IMAGES</div>
<div class="stats">
  Venezuela image archive · {' + '.join(list_robots(archive_dir))} ·
  keywords: Hugo Chavez, Nicolas Maduro, Diosdado Cabello, CNE, Inflacion,
  Guarimberos, Guerra economica, Leopoldo Lopez, Henrique Capriles
</div>
<div class="index-grid">{year_cards}</div>
<footer>
  VIGIPIRATE CUADCOPTER DRONE PROJECT · Miyö Van Stenis ·
  <a href="http://miyovanstenis.com/blog/vigipirate-cuadcopter-drone-project/">miyovanstenis.com</a>
  · Selected by Dani Ploeger for Web Residents «Violent Consumer Media»
</footer>
</body>
</html>"""

    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / "index.html"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html)
    return out_file


def build(archive: Path, output: Path = None, year: int = None, embed=False):
    """Write the gallery; by default inside the archive (so inside the
    encrypted container). Returns the index path, or None if empty."""
    output = output or archive / "gallery"
    years = list_years(archive)
    if not years:
        return None
    for y in ([year] if year else years):
        generate_year_page(archive, y, output, embed)
    return generate_index(archive, output)


def make_server(archive: Path, port=8000):
    """Serve the archive to this computer only (never to the network)."""
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass
    handler = functools.partial(Quiet, directory=str(archive))
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)


def main():
    parser = argparse.ArgumentParser(
        description="VQD Gallery Generator - Vigipirate Quadcopter Drone")
    parser.add_argument("--archive", type=Path, default=ARCHIVE_DIR)
    parser.add_argument("--output",  type=Path, default=None,
                        help="Default: <archive>/gallery")
    parser.add_argument("--year",    type=int, default=None)
    parser.add_argument("--embed",   action="store_true",
                        help="Embed images as base64 (self-contained HTML)")
    parser.add_argument("--serve",   action="store_true",
                        help="Serve on http://127.0.0.1:8000 after generating")
    args = parser.parse_args()

    if args.serve and args.output:
        parser.error("--serve uses <archive>/gallery; do not combine with --output")
    index = build(args.archive, args.output, args.year, args.embed)
    if index is None:
        print("No archive data found. Run the crawler first.")
        return
    print(f"Gallery: {index}")

    if args.serve:
        with make_server(args.archive) as httpd:
            url = f"http://127.0.0.1:{httpd.server_port}/gallery/index.html"
            print(f"Serving {url}  (Ctrl+C to stop)")
            webbrowser.open(url)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
