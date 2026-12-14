<p align="center">
  <img src="docs/vigipirate-triangle.png" alt="Vigipirate triangle, emblem of the VQD project" width="180">
</p>

# VQD_Crawler v2
## Vigipirate Quadcopter Drone (VQD), Level II: Counter-Surveillance Image Archive

**Author:** Miyö Van Stenis · **License:** GNU GPL v3 · **Project:** [vigipirate.schloss-post.com](https://vigipirate.schloss-post.com) · 2015-2026

The state surveils you. It collects images of your protests, your gatherings, your face in a crowd. It organizes them by date, location and association, and uses them to designate, to charge, to disappear.

Level II inverts this operation. You build a system that collects images **of the state**: its officials, its institutions, its security apparatus, its public violence, organized by year and political position, with provenance. The state will continue to surveil you. You will surveil it back. This archive is evidence; it is also what survives.

> **Status: in development.** Storage, filtering, restart, gallery and GUI were tested offline against simulated search engines. The five real engines were **not** validated end to end. Run `python crawler.py --check` before you rely on any of them.

---

## Where this sits in VQD

| Level | Function |
|---|---|
| I | Encrypted storage (VeraCrypt). Do this first. |
| **II** | **Image archive (this repository)** |
| III | Autonomous drone |
| IV | SMS trigger |

## History

The first system was built in 2015 with commercial software, a custom keyword list and a Python script. It became VQD_Crawler v1 during the Web Residency *Violent Consumer Media* (curated by Dani Ploeger, Solitude & ZKM, 2020). By 2025 v1 could not support parallel multi-engine search or full per-image metadata, so v2 was written from scratch.

---

## Before you begin

Level II feeds Level I. Images that can be seized are worthless, and can be turned against you. Before running the crawler:

- [ ] Level I encrypted container mounted
- [ ] VPN active
- [ ] `sources.json` reviewed for your political context
- [ ] Archive directory set **inside the mounted container** (it is *not* the default)

## Requirements

- Any computer with Windows 10/11, macOS 10.14+ or Linux
- **Python 3.9 to 3.12** ([3.11 recommended](https://www.python.org/downloads/)). 3.13+ is not supported.
- At least 10 GB free per year of archive, and an external drive for the encrypted copy
- Internet connection; [VeraCrypt](https://veracrypt.io) for Level I
- Optional: a free [Flickr API key](https://www.flickr.com/services/apps/create), a VPN, a dedicated USB drive for a portable copy

## Installation

### Windows

1. Install Python 3.11 and tick **Add Python to PATH**.
2. Download this repository (Code > Download ZIP) and extract it.
3. Double-click `BUILD.bat`. It finds Python, installs the libraries and builds `VQD_CRAWLER.exe`.
4. Run `dist\VQD_CRAWLER\VQD_CRAWLER.exe`. Do not move the .exe out of that folder.

If the window closes immediately, open PowerShell in the folder and type `.\BUILD.bat` to read the error.

### macOS / Linux

```bash
# macOS:  brew install python@3.11 python-tk@3.11
# Ubuntu: sudo apt install python3.11 python3.11-tk python3.11-venv
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python VQD_CRAWLER_GUI.py
```

Standalone build (optional): `chmod +x build.sh && ./build.sh`

---

## Running it

### Check the engines first

```bash
python crawler.py --check
```
Requests two images from each engine into a temporary folder and prints which ones still work.

### Window (GUI)

`VQD_CRAWLER.exe` or `python VQD_CRAWLER_GUI.py`.

- **Images:** thumbnails of the robot/year folder selected on the left
- **Settings:** robot, year, query, engines, direct site, maximum, **Archive dir**
- **Log:** what was saved, from which engine, at what size

**RUN** starts one search. **Run sources.json** runs every configured job; it takes hours. **STOP** ends after the downloads and engine request already in progress.

The window reads `sources.json` from the folder containing the program. The archive directory is not remembered between sessions: set it each time.

### Command line

```bash
python crawler.py --robot gobierno --year 2024 --query "Nicolas Maduro Venezuela"
python crawler.py --robot oposicion --year 2017 --query "Guarimberos Venezuela" --sources bing flickr imgur
python crawler.py --robot gobierno --year 2016 --site https://minci.gob.ve --depth 2
python crawler.py --config sources.json
python crawler.py --stats
```

Add `--output /path/inside/your/container` to any command. **Without it, images are written to `archive/` next to the program, unencrypted.** `--max` limits images per engine.

Flickr API key: put it in `flickr_api_key` in your local `sources.json` (batch and window), or set the `FLICKR_API_KEY` environment variable (command line). Never commit it.

### Gallery

```bash
python vqd_gallery.py --archive /path/to/archive --serve
```

Builds one page per year inside `<archive>/gallery/`, so it stays inside your container, and serves it at `http://127.0.0.1:8000/gallery/index.html`, visible to this computer only. Images from both robots are shuffled on every reload, as in the localhost display of the 2015 installation at Schloss Post. It needs no internet and transmits nothing.

### Inspector

```bash
python vqd_inspect.py --stats          # also --sources --list --duplicates --export FILE.csv
```
The inspector reads the default `archive/` folder next to the program.

---

## Configuration

Everything collected is decided by `sources.json`: queries, years, robots, engines. Changing it needs no rebuild (when using the .exe, edit the copy next to it).

`VQD_CONFIG_EDITOR.html` opens in any browser, offline:

1. **Keywords:** remove figures that do not apply; add officials, security forces, institutions, opposition figures, human-rights defenders, journalists, detention centres, legal designations used to criminalize dissent.
2. Click **Generate search jobs from keywords**. This **replaces** the current job list.
3. **Search Jobs:** adjust by year, or add a job. The default covers 2014-2025.
4. **Export:** download `sources.json` and replace the file.

### The two robots

The archive is organized around two investigative positions, `gobierno` and `oposicion`. This binary is not a political endorsement of either. The result holds both the state's self-representation and the opposition's documentation of the state.

In another context, rename the robots in `sources.json` to match the power structure you are documenting: those who hold power, and those who resist or document it. The crawler, window, gallery and inspector follow the names; the configuration editor still offers only `gobierno` and `oposicion`.

### Keyword logic

The 2015 list was built from political figures, institutions and terms of violence specific to Venezuela. The 2026 version extends it to the post-2019 crisis, the 2024 election fraud and the post-electoral repression.

---

## Search engines

| Engine | Method | Notes |
|---|---|---|
| Bing | HTML scraping | The Bing Search API was retired in August 2025. Breaks when the layout changes. Treat as unreliable. |
| Flickr | API (key) or scraping | Most useful for protest photography and clear provenance. Get a key for real volume. |
| Imgur | HTML scraping | Terms increasingly restrictive; old anonymous uploads were purged in 2023. |
| Naver | HTML/JSON scraping | South Korean index with a different editorial perspective. |
| Google | `icrawler` library | At most 100 per query; its parser breaks often. |

Engines are queried one after another; each engine's images download over up to 15 parallel connections. Files under 30 KB are discarded.

A failing engine or link is logged and skipped; it does not stop the run. An engine can also return nothing without any error, which is why `--check` exists.

**Priority for future work:** put each source behind a common adapter interface, with a documented way to add one. Endpoints with a two-year half-life should not be hard-coded.

---

## Archive structure and provenance

```
archive/
  gobierno/2014/  image files + metadata.txt
  oposicion/2014/
  logs/
  gallery/
```

One line per image in `metadata.txt`:

```
UTC time | filename | engine | query | image URL | source page | SHA-256
```

The source page is empty when the engine does not report one (Google, for example). The SHA-256 lets you show a file has not changed since collection. It does **not** prove that the image is authentic, or when it was taken.

The crawler is resumable: URLs already in `metadata.txt` are skipped. **Do not delete `metadata.txt`.** It is the archive's memory.

## What to expect

Results vary with network, engine availability and keywords; no figures here are benchmarks. A full batch of the 74 default jobs can run for many hours. Run it overnight, into your encrypted container.

The archive is not curated. It will contain maps, infographics, propaganda, protest photographs, news images, screenshots and material with no visible relation to the query. Curation is a later operation. The first function of the crawler is accumulation: a visual mass that the state did not intend to produce, but which its own image-making generates as a byproduct.

---

## Operational security

If you are documenting state violence where the internet is surveilled, treat the crawler as an operational system. Nothing here guarantees your safety.

- The crawler makes hundreds of requests. Run it behind a VPN, ideally outside the jurisdiction of the state you document.
- Do not use institutional, university or workplace networks, or accounts and machines registered in your name.
- In the country you are documenting, consider Tor as well for the highest-risk sessions. The crawler does not configure Tor or a VPN for you.
- Write directly into the encrypted container. Keep no unencrypted copies.
- Keep the container in at least two geographic locations, and unmounted when not in use.
- Logs and metadata record your queries and times. They belong inside the container too. Your operating system may also keep traces outside it (recent files, thumbnails, swap).

## Legal

In the EU, an archive of images of identifiable people is personal-data processing, and **you are its controller**. You are responsible for necessity and data minimization. The defence this project relies on is the exemption for journalistic and artistic expression (GDPR art. 85 and the corresponding provisions of the French *loi Informatique et Libertés*). Know which exemption you rely on before you need it.

Collected images keep their original copyright. Automated collection may breach a search engine's terms of service. This is not legal advice.

**Do not publish your archive to a public repository.** The code is open source; the archive you build is not part of it, and it is your responsibility.

---

## Why

The state erases. Search engines delist. Platforms remove. News archives disappear behind paywalls or are deleted. The crawler operates before the erasure, recording what was visible, on these dates, from these sources, under these keywords. Ariella Azoulay argues that to preserve is to refuse the logic of erasure. Not: here is the truth about Venezuela. But: the destruction has not yet succeeded.

Chamayou describes the drone as a machine that makes the target permanently legible from a distance, at no risk to the sovereign. VQD inverts this logic. The crawler watches the state back.

## References

- Azoulay, Ariella Aisha. *Potential History: Unlearning Imperialism.* Verso, 2019.
- Brunton, Finn and Helen Nissenbaum. *Obfuscation.* MIT Press, 2015.
- Chamayou, Grégoire. *A Theory of the Drone.* The New Press, 2015.
- Critical Art Ensemble. *The Electronic Disturbance.* Autonomedia, 1994.
- Glissant, Édouard. *Poetics of Relation.* University of Michigan Press, 1997.
- Mbembe, Achille. "Necropolitics." *Public Culture* 15, no. 1 (2003).
- Weizman, Eyal. *Forensic Architecture.* Zone Books, 2017.

## Files

| File | Purpose |
|---|---|
| `crawler.py` | Engine and command line |
| `VQD_CRAWLER_GUI.py` | Window |
| `vqd_gallery.py` / `vqd_inspect.py` | Gallery and inspector |
| `VQD_CONFIG_EDITOR.html` | Offline configuration editor |
| `sources.json` | Search jobs |
| `BUILD.bat`, `build.sh`, `VQD_CRAWLER.spec` | Builds |
| `tests/` | Offline tests: `python -m unittest discover tests` |
| `LICENSE`, `NOTICE` | GPL v3 and copyright notice |
| `docs/` | Project emblem and Level II poster |

---

## Level II recipe

![Level II poster: vqd_crawler, surveil those who surveil you](docs/level2-recipe.png)

*Concept poster, not documentation: its commands, figures and screens are illustrative. Follow the instructions above.*
