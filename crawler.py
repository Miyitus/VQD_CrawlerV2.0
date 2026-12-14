"""
VQD Crawler - Vigipirate Quadcopter Drone
Level II: Counter-Surveillance Image Archive

Sources: Bing, Flickr, Imgur, Naver, Google, direct site crawl
Author: Miyö Van Stenis
"""

import os
import re
import sys
import json
import tempfile
import time
import logging
import hashlib
import argparse
import requests
import urllib.parse
from pathlib import Path
from datetime import datetime
from typing import Optional
from bs4 import BeautifulSoup
from PIL import Image
import io
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

# ─── CONFIGURATION ────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).parent / "archive"

UA_FIREFOX = "Mozilla/5.0 (Windows NT 10.0; WOW64; rv:55.0) Gecko/20100101 Firefox/55.0"
UA_CHROME  = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

HEADERS_BASE = {
    "Accept-Language": "es-VE,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
}
HEADERS = {**HEADERS_BASE, "User-Agent": UA_CHROME}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp",
                    ".tif", ".tiff", ".bmp", ".jp2"}
MIN_FILE_SIZE    = 30 * 1024
REQUEST_DELAY    = 0.3        # seconds between requests
MAX_WORKERS      = 15
MAX_PER_QUERY    = 200

STOP = threading.Event()      # set by the GUI STOP button
_claimed = set()              # (folder, url) already taken in this session
_claim_lock = threading.Lock()

# ─── THREAD-SAFE METADATA LOG ────────────────────────────────────────────────
_meta_locks = {}
_meta_lock_global = threading.Lock()

def _get_meta_lock(path: Path) -> threading.Lock:
    key = str(path)
    with _meta_lock_global:
        if key not in _meta_locks:
            _meta_locks[key] = threading.Lock()
        return _meta_locks[key]

def _field(value) -> str:
    """One metadata column: no line breaks and no column separator."""
    return str(value).replace("|", "%7C").replace("\r", " ").replace("\n", " ")

def append_metadata(output_dir: Path, filename: str, image_url: str,
                    source_engine: str, query: str, source_page_url: str = "",
                    sha256: str = ""):
    """One line per image:
    time | file | engine | query | image URL | source page | sha256"""
    meta_file = output_dir / "metadata.txt"
    cols = (datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'), filename,
            source_engine, query, image_url, source_page_url, sha256)
    with _get_meta_lock(meta_file):
        with open(meta_file, "a", encoding="utf-8") as f:
            f.write(" | ".join(_field(c) for c in cols) + "\n")

# ─── LOGGING ─────────────────────────────────────────────────────────────────

def setup_logging(log_path: Path) -> logging.Logger:
    """Fresh handlers on every run, so logs follow the chosen archive folder."""
    log_path.mkdir(parents=True, exist_ok=True)
    log_file = log_path / f"crawler_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    logger = logging.getLogger("vqd")
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handlers = [logging.FileHandler(log_file, encoding="utf-8")]
    if sys.stdout:                      # None in a windowed .exe
        handlers.append(logging.StreamHandler(sys.stdout))
    for h in handlers:
        h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S"))
        logger.addHandler(h)
    return logger

# ─── OUTPUT ───────────────────────────────────────────────────────────────────

def get_output_dir(robot: str, year: int) -> Path:
    path = BASE_DIR / robot / str(year)
    path.mkdir(parents=True, exist_ok=True)
    return path

_fname_lock = threading.Lock()

def safe_filename(url: str, index: int, ext: str = ".jpg") -> str:
    try:
        name = Path(urllib.parse.urlparse(url).path).name
        name = re.sub(r"[^\w\-_\.]", "_", name)
        if name and len(name) > 4:
            stem = Path(name).stem[:80]
            e    = Path(name).suffix.lower() or ext
            return f"{stem}{e}"
    except Exception:
        pass
    return f"img_{int(time.time()*1000)}_{index:04d}{ext}"

def already_downloaded(output_dir: Path, image_url: str) -> bool:
    meta_file = output_dir / "metadata.txt"
    if not meta_file.exists():
        return False
    with _get_meta_lock(meta_file):
        text = meta_file.read_text(encoding="utf-8", errors="replace")
    return f"| {_field(image_url)} |" in text

# ─── SINGLE IMAGE DOWNLOAD ────────────────────────────────────────────────────

def download_image(session, image_url, source_page_url, source_engine,
                   query, robot, year, index, logger) -> Optional[Path]:
    if STOP.is_set():
        return None
    output_dir = get_output_dir(robot, year)
    key = (str(output_dir), image_url)
    with _claim_lock:                   # two threads never take the same URL
        if key in _claimed:
            return None
        _claimed.add(key)
    saved = False
    try:
        if already_downloaded(output_dir, image_url):
            saved = True
            return None
        time.sleep(REQUEST_DELAY)
        resp = session.get(image_url, timeout=12,
                           headers={**HEADERS, "Referer": source_page_url or image_url})
        resp.raise_for_status()
        content = resp.content
        if len(content) < MIN_FILE_SIZE:
            return None

        # The extension comes from the image data, never from the URL
        try:
            img = Image.open(io.BytesIO(content))
            img.verify()
            ext = {"JPEG": ".jpg", "PNG": ".png", "GIF": ".gif", "WEBP": ".webp",
                   "BMP": ".bmp", "TIFF": ".tif"}[img.format]
        except Exception:
            return None

        stem = Path(safe_filename(image_url, index, ext)).stem
        with _fname_lock:
            file_path = output_dir / f"{stem}{ext}"
            counter   = 1
            while file_path.exists():
                file_path = output_dir / f"{stem}_{counter}{ext}"
                counter += 1
            file_path.write_bytes(content)
        append_metadata(output_dir, file_path.name, image_url, source_engine,
                        query, source_page_url, hashlib.sha256(content).hexdigest())
        saved = True
        logger.info(f"Saved [{robot}/{year}] {file_path.name} "
                    f"({len(content)//1024}KB) from {source_engine}")
        return file_path

    except Exception as e:
        logger.warning(f"[{source_engine}] skipped {image_url[:100]} ({type(e).__name__})")
        return None
    finally:
        if not saved:                   # allow a retry later
            with _claim_lock:
                _claimed.discard(key)

# ─── PARALLEL BATCH DOWNLOAD ──────────────────────────────────────────────────

def download_batch(session, url_pairs, source_engine, query,
                   robot, year, logger, start_index=0) -> int:
    def _dl(args):
        img_url, src_url, idx = args
        return download_image(session, img_url, src_url, source_engine,
                              query, robot, year, idx, logger)

    tasks = [(img, src, start_index + i)
             for i, (img, src) in enumerate(url_pairs)]
    downloaded = 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for result in as_completed(pool.submit(_dl, t) for t in tasks):
            if result.result():
                downloaded += 1
    return downloaded

# ─── SOURCE: BING ─────────────────────────────────────────────────────────────
# https://www.bing.com/images/async?q=QUERY&async=content&first=OFFSET&count=35
# Image regex: ;murl&quot;:&quot;(.+?)&quot;,
# Source regex: ;purl&quot;:&quot;(.+?)&quot;,
# Offset: 35 per page, max 1000

def search_bing(session, query, robot, year, max_images, logger) -> int:
    logger.info(f"[Bing] Searching: {query}")
    downloaded = 0
    offset     = 1

    bing_session = requests.Session()
    bing_session.headers.update({
        **HEADERS_BASE,
        "User-Agent": UA_FIREFOX,
        "Referer": "https://www.bing.com/",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })

    while downloaded < max_images and not STOP.is_set():
        try:
            resp = bing_session.get(
                "https://www.bing.com/images/async",
                params={"q": query, "async": "content",
                        "first": str(offset), "count": "35"},
                timeout=20,
            )
            resp.raise_for_status()
            html = resp.text
            if not html.strip() or "No results" in html:
                break

            image_urls  = re.findall(r';murl&quot;:&quot;(.+?)&quot;,', html)
            source_urls = re.findall(r';purl&quot;:&quot;(.+?)&quot;,', html)

            if not image_urls:
                # fallback for layout changes
                image_urls  = re.findall(r'"murl":"(https?://[^"]+)"', html)
                source_urls = re.findall(r'"purl":"(https?://[^"]+)"', html)

            if not image_urls:
                logger.info("[Bing] No more parseable results")
                break

            batch = []
            for i, img_url in enumerate(image_urls):
                if downloaded + len(batch) >= max_images:
                    break
                src_url = source_urls[i] if i < len(source_urls) else ""
                batch.append((img_url, src_url))

            downloaded += download_batch(session, batch, "bing", query,
                                         robot, year, logger, downloaded)
            offset += 35
            if offset > 1000:
                break

        except requests.exceptions.ConnectionError:
            logger.error("[Bing] Connection failed")
            break
        except Exception as e:
            logger.error(f"[Bing] {e}")
            break

    logger.info(f"[Bing] Total: {downloaded} images")
    return downloaded

# ─── SOURCE: FLICKR ───────────────────────────────────────────────────────────

def search_flickr(session, query, robot, year, max_images,
                  logger, api_key=None) -> int:
    logger.info(f"[Flickr] Searching: {query}")
    downloaded = 0

    if api_key:
        page = 1
        while downloaded < max_images and not STOP.is_set():
            try:
                resp = session.get("https://api.flickr.com/services/rest/",
                    params={"method":"flickr.photos.search","api_key":api_key,
                            "text":query,"sort":"relevance","content_type":"1",
                            "extras":"url_o,url_l,url_z,url_m","format":"json",
                            "nojsoncallback":"1","per_page":"100","page":str(page)},
                    timeout=15)
                resp.raise_for_status()
                data   = resp.json()
                photos = data.get("photos",{}).get("photo",[])
                if not photos:
                    break

                batch = []
                for photo in photos:
                    if downloaded + len(batch) >= max_images:
                        break
                    img_url = (photo.get("url_o") or photo.get("url_l") or
                               photo.get("url_z") or photo.get("url_m"))
                    if not img_url:
                        farm, srv = photo.get("farm"), photo.get("server")
                        pid, sec  = photo.get("id"), photo.get("secret")
                        if all([farm, srv, pid, sec]):
                            img_url = f"https://farm{farm}.staticflickr.com/{srv}/{pid}_{sec}_b.jpg"
                        else:
                            continue
                    src_url = f"https://www.flickr.com/photos/{photo.get('owner')}/{photo.get('id')}"
                    batch.append((img_url, src_url))

                downloaded += download_batch(session, batch, "flickr", query,
                                             robot, year, logger, downloaded)
                if page >= data.get("photos",{}).get("pages",1):
                    break
                page += 1
            except Exception as e:
                logger.error(f"[Flickr API] {str(e).replace(api_key, '***')}")
                break
    else:
        page = 1
        while downloaded < max_images and not STOP.is_set():
            try:
                resp = session.get(
                    "https://www.flickr.com/search/",
                    params={"text": query, "view_all": "1", "page": str(page)},
                    headers={**HEADERS, "User-Agent": UA_FIREFOX},
                    timeout=15)
                resp.raise_for_status()

                # Extract "o", "z", or "l" size URLs (original/large/medium)
                sizes_blocks = re.findall(r'"sizes":\{(.+?\})\}', resp.text)
                batch = []
                for block in sizes_blocks:
                    if downloaded + len(batch) >= max_images:
                        break
                    match = re.search(r'"[ozl]":.+?"url":"([^"]+)"', block)
                    if match:
                        img_url = match.group(1).replace("\\/", "/")
                        batch.append((img_url, resp.url))

                if not batch:
                    # fallback: grab staticflickr.com img tags
                    soup = BeautifulSoup(resp.text, "lxml")
                    for img in soup.find_all("img", src=re.compile(r"staticflickr\.com")):
                        src = img.get("src","")
                        if src:
                            large = re.sub(r"_[mstzb](\.[a-z]+)$", r"_b\1", src)
                            if large.startswith("//"): large = "https:" + large
                            batch.append((large, resp.url))

                if not batch:
                    break

                downloaded += download_batch(session, batch, "flickr", query,
                                             robot, year, logger, downloaded)
                if page >= 50:
                    break
                page += 1
            except Exception as e:
                logger.error(f"[Flickr scrape] {e}")
                break

    logger.info(f"[Flickr] Total: {downloaded} images")
    return downloaded

# ─── SOURCE: IMGUR ────────────────────────────────────────────────────────────
# URL: https://imgur.com/search/score/all/page/OFFSET?scrolled&q=QUERY

def search_imgur(session, query, robot, year, max_images, logger) -> int:
    logger.info(f"[Imgur] Searching: {query}")
    downloaded = 0
    page       = 1

    while downloaded < max_images and not STOP.is_set():
        try:
            resp = session.get(
                f"https://imgur.com/search/score/all/page/{page}",
                params={"scrolled": "", "q": query},
                headers={**HEADERS, "User-Agent": UA_FIREFOX},
                timeout=15,
            )
            resp.raise_for_status()

            # Imgur thumbnails end in 'b' (big) — remove 'b' for full size
            matches = re.findall(r'src="([^"]+)b(\.[^"]+)"', resp.text)

            if not matches:
                break

            batch = []
            for base_url, ext in matches:
                if downloaded + len(batch) >= max_images:
                    break
                full_url = f"{base_url}{ext}"  # remove 'b' thumbnail suffix
                if full_url.startswith("//"):
                    full_url = "https:" + full_url
                if "imgur.com" in full_url:
                    batch.append((full_url, resp.url))

            if not batch:
                break

            downloaded += download_batch(session, batch, "imgur", query,
                                         robot, year, logger, downloaded)
            page += 1
            if page > 50:
                break

        except Exception as e:
            logger.error(f"[Imgur] {e}")
            break

    logger.info(f"[Imgur] Total: {downloaded} images")
    return downloaded

# ─── SOURCE: NAVER ────────────────────────────────────────────────────────────
# URL: s.search.naver.com/imagesearch/instant/search.naver
#      ?where=image&section=image&query=QUERY&json_type=6&start=OFFSET&display=100
# Offset: 100 per page, max 3000 results

def search_naver(session, query, robot, year, max_images, logger) -> int:
    logger.info(f"[Naver] Searching: {query}")
    downloaded = 0
    offset     = 1

    while downloaded < max_images and not STOP.is_set():
        try:
            resp = session.get(
                "https://s.search.naver.com/imagesearch/instant/search.naver",
                params={"where":"image","section":"image","query":query,
                        "json_type":"6","start":str(offset),"display":"100"},
                headers={**HEADERS, "User-Agent": UA_FIREFOX,
                         "Referer": "https://www.naver.com"},
                timeout=15,
            )
            resp.raise_for_status()

            # Also get thumbnail and source page
            img_urls = re.findall(r'"originalUrl":"([^"\\]+)"', resp.text)
            src_urls = re.findall(r'"link":"([^"\\]+)"', resp.text)
            thumb_urls = re.findall(r'"thumb":"([^"\\]+)"', resp.text)

            if not img_urls:
                # Try JSON parse
                try:
                    data = resp.json()
                    items = data.get("items", [])
                    img_urls  = [i.get("originalUrl","") for i in items if i.get("originalUrl")]
                    src_urls  = [i.get("link","") for i in items]
                except Exception:
                    pass

            if not img_urls:
                logger.info("[Naver] No more results")
                break

            batch = []
            for i, img_url in enumerate(img_urls):
                if downloaded + len(batch) >= max_images:
                    break
                if not img_url.startswith("http"):
                    continue
                src_url = src_urls[i] if i < len(src_urls) else ""
                batch.append((img_url, src_url))

            if not batch:
                break

            downloaded += download_batch(session, batch, "naver", query,
                                         robot, year, logger, downloaded)
            offset += 100
            if offset > 3000:
                break

        except Exception as e:
            logger.error(f"[Naver] {e}")
            break

    logger.info(f"[Naver] Total: {downloaded} images")
    return downloaded

# ─── SOURCE: GOOGLE ───────────────────────────────────────────────────────────
# Using icrawler as it handles Google's anti-scrape

def search_google(session, query, robot, year, max_images, logger) -> int:
    logger.info(f"[Google] Searching: {query}")
    downloaded = 0
    try:
        from icrawler import ImageDownloader
        from icrawler.builtin import GoogleImageCrawler
        found = []

        class Collect(ImageDownloader):
            def download(self, task, default_ext, timeout=5, max_retry=3, **kwargs):
                found.append(task["file_url"])
                self.fetched_num += 1

        with tempfile.TemporaryDirectory() as tmp:
            crawler = GoogleImageCrawler(downloader_cls=Collect,
                                         storage={"root_dir": tmp},
                                         log_level=logging.CRITICAL)
            crawler.crawl(keyword=query, max_num=min(max_images, 100))
        downloaded = download_batch(session, [(u, "") for u in found], "google",
                                    query, robot, year, logger)
    except ImportError:
        logger.warning("[Google] icrawler not available - skipping")
    except Exception as e:
        logger.error(f"[Google] {e}")

    logger.info(f"[Google] Total: {downloaded} images")
    return downloaded

# ─── SOURCE: DIRECT SITE CRAWL ───────────────────────────────────────────────
# DownloadTargetFilesFromExternalSites=True
# ExplorationLimit=selEntireSite

def crawl_site(session, start_url, robot, year,
               max_images, max_depth, logger) -> int:
    logger.info(f"[Site] Crawling: {start_url}")
    visited    = set()
    to_visit   = [(start_url, 0)]
    downloaded = 0
    domain     = urllib.parse.urlparse(start_url).netloc

    while to_visit and downloaded < max_images and not STOP.is_set():
        url, depth = to_visit.pop(0)
        if url in visited:
            continue
        visited.add(url)

        try:
            time.sleep(REQUEST_DELAY)
            resp = session.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "lxml")

            batch = []
            for img in soup.find_all("img"):
                if downloaded + len(batch) >= max_images:
                    break
                src = (img.get("src") or img.get("data-src") or
                       img.get("data-lazy-src"))
                if not src:
                    continue
                img_url = urllib.parse.urljoin(url, src)
                ext     = Path(urllib.parse.urlparse(img_url).path).suffix.lower()
                if ext and ext not in IMAGE_EXTENSIONS:
                    continue
                batch.append((img_url, url))

            downloaded += download_batch(session, batch,
                                         f"site:{domain}", start_url,
                                         robot, year, logger, downloaded)

            if depth < max_depth:
                for link in soup.find_all("a", href=True):
                    href = urllib.parse.urljoin(url, link["href"])
                    p    = urllib.parse.urlparse(href)
                    if p.netloc == domain and p.scheme in ("http","https"):
                        if href not in visited:
                            to_visit.append((href, depth+1))

        except Exception as e:
            logger.warning(f"[Site] {url[:100]} failed ({type(e).__name__}: {e})")

    logger.info(f"[Site] Total: {downloaded} images")
    return downloaded

# ─── STATS ────────────────────────────────────────────────────────────────────

def list_robots(base: Path) -> list:
    """Robot folders are whatever sources.json named them."""
    if not base.exists():
        return []
    return sorted(d.name for d in base.iterdir()
                  if d.is_dir() and d.name not in ("logs", "gallery"))

def print_archive_stats(robot=None) -> None:
    print("\n-- VQD Archive --------------------------------------")
    total_imgs = 0
    total_size = 0
    for r in ([robot] if robot else list_robots(BASE_DIR)):
        rd = BASE_DIR / r
        if not rd.exists():
            continue
        print(f"\n  {r}")
        for yd in sorted(rd.iterdir()):
            if not yd.is_dir():
                continue
            imgs = [f for f in yd.iterdir() if f.suffix.lower() in IMAGE_EXTENSIONS]
            size = sum(f.stat().st_size for f in imgs)
            total_imgs += len(imgs)
            total_size += size
            print(f"    {yd.name}: {len(imgs):>4} images  ({size/1024/1024:.1f} MB)")
    print(f"\n  Total: {total_imgs} images  ({total_size/1024/1024:.1f} MB)")
    print("-----------------------------------------------------\n")

# ─── BATCH ────────────────────────────────────────────────────────────────────

ENGINES = ("bing", "flickr", "imgur", "naver", "google")

def run_job(session, robot, year, query, sources, max_images, logger,
            flickr_key=None) -> int:
    """Run one query on the chosen engines (shared by CLI, batch and GUI)."""
    flickr_key = flickr_key or os.environ.get("FLICKR_API_KEY")
    total = 0
    for name in ENGINES:
        if name not in sources or STOP.is_set():
            continue
        fn = globals()[f"search_{name}"]
        extra = {"api_key": flickr_key} if name == "flickr" else {}
        total += fn(session, query, robot, year, max_images, logger, **extra)
    return total

def load_config(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def run_from_config(config_path: Path, logger: logging.Logger) -> None:
    config        = load_config(config_path)
    session       = requests.Session()
    session.headers.update(HEADERS)
    flickr_key    = config.get("flickr_api_key") or None
    max_per_query = config.get("max_per_query", MAX_PER_QUERY)

    for job in config.get("jobs", []):
        if STOP.is_set():
            logger.warning("Stopped by user")
            break
        # Skip comment-only entries
        if not job.get("robot") or not job.get("year"):
            continue
        robot, year = job["robot"], job["year"]
        query       = job.get("query", "")
        site_urls   = job.get("site_urls", [])
        logger.info(f"JOB: robot={robot} year={year} query={query}")

        total = 0
        if query:
            total += run_job(session, robot, year, query,
                             job.get("sources", ENGINES), max_per_query,
                             logger, flickr_key)
        for site_url in site_urls:
            total += crawl_site(session, site_url, robot, year, max_per_query,
                                job.get("site_depth", 2), logger)
        logger.info(f"JOB COMPLETE: {total} images")

    print_archive_stats()

def check_engines(logger) -> int:
    """Try 2 images per engine in a throwaway folder; report which still work."""
    global BASE_DIR
    old, results = BASE_DIR, {}
    with tempfile.TemporaryDirectory() as tmp:
        BASE_DIR = Path(tmp)
        for name in ENGINES:
            results[name] = run_job(requests.Session(), "check", 2024,
                                    "Caracas 2024", (name,), 2, logger)
        BASE_DIR = old
    for name, n in results.items():
        logger.info(f"CHECK {name:7} {'OK' if n else 'NO IMAGES - do not rely on it'}")
    return 0 if all(results.values()) else 1

# ─── CLI ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="VQD Crawler - Vigipirate Quadcopter Drone")
    parser.add_argument("--config",  type=Path)
    parser.add_argument("--robot",   type=str)
    parser.add_argument("--year",    type=int)
    parser.add_argument("--query",   type=str)
    parser.add_argument("--sources", nargs="+",
        choices=["bing","flickr","imgur","naver","google"],
        default=["bing","flickr","imgur","naver","google"])
    parser.add_argument("--site",    type=str)
    parser.add_argument("--depth",   type=int, default=2)
    parser.add_argument("--max",     type=int, default=MAX_PER_QUERY)
    parser.add_argument("--stats",   action="store_true")
    parser.add_argument("--output",  type=Path, default=None)
    parser.add_argument("--check",   action="store_true",
                        help="Test each search engine and exit")
    args = parser.parse_args()

    global BASE_DIR
    if args.output:
        BASE_DIR = args.output

    if args.stats:                      # read-only: writes no log
        print_archive_stats(args.robot)
        return

    logger = setup_logging(BASE_DIR / "logs")
    logger.info("VQD Crawler v2.0 - Vigipirate Quadcopter Drone")

    if args.check:
        sys.exit(check_engines(logger))

    if args.config:
        if not args.config.exists():
            logger.error(f"Config not found: {args.config}")
            sys.exit(1)
        run_from_config(args.config, logger)
        return

    if not args.robot or not args.year:
        parser.error("--robot and --year required")

    session = requests.Session()
    session.headers.update(HEADERS)
    total = 0

    if args.site:
        total += crawl_site(session, args.site, args.robot,
                            args.year, args.max, args.depth, logger)
    else:
        if not args.query:
            parser.error("--query required")
        total += run_job(session, args.robot, args.year, args.query,
                         args.sources, args.max, logger)

    logger.info(f"\nDone. {total} images collected.")
    print_archive_stats(args.robot)

if __name__ == "__main__":
    main()
