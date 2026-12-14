# VQD_Crawler v2: notes for Claude Code

Python 3.9-3.12 image-archive crawler (VQD Level II). Read README.md first.

- `crawler.py` engine + CLI; `VQD_CRAWLER_GUI.py` tkinter window; `vqd_gallery.py`, `vqd_inspect.py` read `metadata.txt`.
- Run: `python VQD_CRAWLER_GUI.py`. Test engines live: `python crawler.py --check`.
- Offline tests: `python -m unittest discover tests`
- Crawl threads never touch tkinter; they queue messages (`_events`).
- Keep `metadata.txt` columns in order; append new ones at the end.
- Never commit `archive/`, API keys, or personal data.
