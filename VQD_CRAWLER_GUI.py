"""
VQD_CRAWLER — Vigipirate Quadcopter Drone
Level II: Counter-Surveillance Image Archive

GUI — layout with thumbnail grid, year tree, download progress.
Runs crawler engine in-process (no subprocess) to fix the exe duplication bug.
"""

import os
import sys
import json
import time
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# ─── PATHS ────────────────────────────────────────────────────────────────────

def get_base_dir():
    """
    When frozen as exe: data files are in sys._MEIPASS (temp extraction dir).
    The exe itself is in sys.executable.parent — used for the archive folder.
    """
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).parent

def get_exe_dir():
    """Directory containing the exe — used for archive and sources.json."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).parent

BASE_DIR        = get_base_dir()      # data files (crawler.py, etc.)
EXE_DIR         = get_exe_dir()       # next to the exe (archive, sources.json)
SOURCES_JSON    = EXE_DIR / "sources.json"
ICON_PATH       = BASE_DIR / "VQD_CRAWLER.ico"
ICON_PNG        = BASE_DIR / "VQD_CRAWLER_icon.png"
DEFAULT_ARCHIVE = EXE_DIR / "archive"

# ─── COLORS ───────────────────────────────────────────────────────────────────
BG      = "#1c1c1c"
PANEL   = "#252525"
DARKER  = "#161616"
BORDER  = "#3a3a3a"
ORANGE  = "#f5a623"
WHITE   = "#e8e8e8"
GREY    = "#7a7a7a"
GREEN   = "#4caf50"
RED     = "#e53935"
YELLOW  = "#ffb300"

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff", ".bmp"}
_thumb_cache = {}


def make_thumb(path: Path, size=96):
    key = str(path)
    if key in _thumb_cache:
        return _thumb_cache[key]
    try:
        from PIL import Image, ImageTk
        img = Image.open(path)
        img.thumbnail((size, size), Image.LANCZOS)
        sq = Image.new("RGB", (size, size), (28, 28, 28))
        x = (size - img.width) // 2
        y = (size - img.height) // 2
        sq.paste(img, (x, y))
        tk_img = ImageTk.PhotoImage(sq)
        _thumb_cache[key] = tk_img
        return tk_img
    except Exception:
        return None


# ─── CRAWLER ENGINE (in-process) ──────────────────────────────────────────────

_engine = None

def _load_crawler():
    """Load once, so the STOP flag is shared with the running crawl."""
    global _engine
    if _engine is None:
        _engine = _load_module("crawler")
    return _engine


def _load_module(name):
    import importlib.util
    p = BASE_DIR / f"{name}.py"
    if not p.exists():
        raise FileNotFoundError(f"{name}.py not found at {p}")
    spec = importlib.util.spec_from_file_location(f"vqd_{name}", str(p))
    mod  = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_gui_logger(mod, archive_dir, log_cb):
    import logging
    class GUIHandler(logging.Handler):
        def emit(self, record):
            msg = self.format(record)
            tag = "info"
            if record.levelno >= logging.ERROR:    tag = "error"
            elif record.levelno >= logging.WARNING: tag = "warn"
            elif "Saved" in msg:                   tag = "saved"
            elif "JOB" in msg:                     tag = "header"
            log_cb(msg, tag)
    logger = mod.setup_logging(Path(archive_dir) / "logs")
    h = GUIHandler()
    h.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(h)
    return logger


def run_crawler_inprocess(robot, year, query, sources, site_url, depth,
                           max_images, archive_dir, log_cb, done_cb):
    try:
        import requests
        mod = _load_crawler()
        mod.BASE_DIR = Path(archive_dir)
        logger  = _make_gui_logger(mod, archive_dir, log_cb)
        session = requests.Session()
        session.headers.update(mod.HEADERS)
        key = None
        if SOURCES_JSON.exists():
            key = mod.load_config(SOURCES_JSON).get("flickr_api_key") or None

        if site_url:
            total = mod.crawl_site(session, site_url, robot, int(year),
                                   max_images, depth, logger)
        else:
            total = mod.run_job(session, robot, int(year), query, sources,
                                max_images, logger, key)

        log_cb(f"── Done: {total} images collected ──", "saved")
        done_cb(0)
    except Exception as e:
        import traceback
        log_cb(f"ERROR: {e}\n{traceback.format_exc()}", "error")
        done_cb(-1)


def run_batch_inprocess(archive_dir, log_cb, done_cb):
    try:
        mod = _load_crawler()
        mod.BASE_DIR = Path(archive_dir)
        logger = _make_gui_logger(mod, archive_dir, log_cb)
        mod.run_from_config(SOURCES_JSON, logger)
        done_cb(0)
    except Exception as e:
        import traceback
        log_cb(f"ERROR: {e}\n{traceback.format_exc()}", "error")
        done_cb(-1)


def robot_names():
    """Robot names come from sources.json, so another context can rename them."""
    try:
        jobs = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))["jobs"]
        names = list(dict.fromkeys(j["robot"] for j in jobs if j.get("robot")))
    except Exception:
        names = []
    return names or ["gobierno", "oposicion"]


# ─── THUMBNAIL GRID ───────────────────────────────────────────────────────────

class ThumbnailGrid(tk.Frame):
    THUMB = 100
    PAD   = 5

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=DARKER, **kw)
        self._path = None

        self.canvas = tk.Canvas(self, bg=DARKER, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.inner = tk.Frame(self.canvas, bg=DARKER)
        self._cwin = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")

        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(
                            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<MouseWheel>",
                         lambda e: self.canvas.yview_scroll(
                             int(-1*(e.delta/120)), "units"))

    def _on_resize(self, e):
        self.canvas.itemconfig(self._cwin, width=e.width)

    def load_folder(self, folder: Path):
        self._path = folder
        for w in self.inner.winfo_children():
            w.destroy()
        _thumb_cache.clear()

        files = sorted([f for f in folder.iterdir()
                        if f.suffix.lower() in IMAGE_EXT]) \
                if folder.exists() else []

        if not files:
            tk.Label(self.inner, text="No images",
                     fg=GREY, bg=DARKER, font=("Arial", 11)).pack(pady=60)
            return

        self._generation = getattr(self, "_generation", 0) + 1
        self._render(files, self._generation)

    def _render(self, files, generation, start=0, rf=None):
        """Draw 12 thumbnails, then yield to the interface (main thread only)."""
        if generation != getattr(self, "_generation", 0):
            return                          # another folder was selected
        W = self.canvas.winfo_width() or 800
        cols = max(1, (W - self.PAD) // (self.THUMB + self.PAD))

        for i, f in enumerate(files[start:start + 12], start):
            if rf is None or not rf.winfo_exists() or (i == start and i % cols == 0):
                rf = tk.Frame(self.inner, bg=DARKER)
                rf.pack(fill=tk.X, padx=self.PAD, pady=self.PAD // 2)
            if i % cols == 0 and i > start:
                rf = tk.Frame(self.inner, bg=DARKER)
                rf.pack(fill=tk.X, padx=self.PAD, pady=self.PAD // 2)

            cell = tk.Frame(rf, bg=DARKER,
                            width=self.THUMB, height=self.THUMB + 18)
            cell.pack(side=tk.LEFT, padx=self.PAD // 2)
            cell.pack_propagate(False)

            img = make_thumb(f, self.THUMB)
            if img:
                lbl = tk.Label(cell, image=img, bg=DARKER, cursor="hand2")
                lbl.image = img
                lbl.pack()
            else:
                tk.Label(cell, text="img", fg=GREY, bg=DARKER,
                         width=8, height=5).pack()

            name = (f.name[:13] + "…") if len(f.name) > 14 else f.name
            tk.Label(cell, text=name, fg=GREY, bg=DARKER,
                     font=("Arial", 7), wraplength=self.THUMB).pack()


        end = start + 12
        if end < len(files):
            next_rf = None if end % cols == 0 else rf
            self.after(10, self._render, files, generation, end, next_rf)


# ─── MAIN APP ─────────────────────────────────────────────────────────────────

class VQDCrawlerApp(tk.Tk):

    def __init__(self):
        super().__init__()
        self._events = queue.Queue()
        self.after(300, self._drain_events)
        self.title("VQD_CRAWLER  ·  Vigipirate Quadcopter Drone")
        self.configure(bg=BG)
        self.geometry("1200x740")
        self.minsize(900, 600)
        self._set_icon()

        self.archive_dir      = tk.StringVar(value=str(DEFAULT_ARCHIVE))
        self.is_running       = False
        self.crawl_thread     = None
        self.current_folder   = None

        self._build_menu()
        self._build_ui()
        self._populate_tree()
        self.after(4000, self._auto_refresh)

    # ── icon ──────────────────────────────────────────────────────────────────

    def _set_icon(self):
        try:
            if ICON_PATH.exists():
                self.iconbitmap(str(ICON_PATH))
            elif ICON_PNG.exists():
                self.iconphoto(True, tk.PhotoImage(file=str(ICON_PNG)))
        except Exception:
            pass

    # ── menu ──────────────────────────────────────────────────────────────────

    def _build_menu(self):
        mb = tk.Menu(self, bg=PANEL, fg=WHITE,
                     activebackground=ORANGE, activeforeground=BG)
        fm = tk.Menu(mb, tearoff=0, bg=PANEL, fg=WHITE,
                     activebackground=ORANGE, activeforeground=BG)
        fm.add_command(label="Set Archive Folder…",  command=self._browse_archive)
        fm.add_command(label="Open Archive Folder",  command=self._open_archive_folder)
        fm.add_command(label="Config Editor (browser)", command=self._open_config_editor)
        fm.add_command(label="Generate Gallery",      command=self._generate_gallery)
        fm.add_command(label="Serve Gallery (localhost)", command=self._serve_gallery)
        fm.add_command(label="Edit sources.json",    command=self._edit_sources)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.quit)
        mb.add_cascade(label="File", menu=fm)

        rm = tk.Menu(mb, tearoff=0, bg=PANEL, fg=WHITE,
                     activebackground=ORANGE, activeforeground=BG)
        for r in robot_names():
            rm.add_command(label=r, command=lambda r=r: self.var_robot.set(r))
        mb.add_cascade(label="Robots", menu=rm)

        am = tk.Menu(mb, tearoff=0, bg=PANEL, fg=WHITE,
                     activebackground=ORANGE, activeforeground=BG)
        am.add_command(label="About", command=self._show_about)
        mb.add_cascade(label="About", menu=am)
        self.config(menu=mb)

    # ── layout ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # Toolbar
        tb = tk.Frame(self, bg=PANEL, height=44)
        tb.pack(fill=tk.X)
        tb.pack_propagate(False)
        tk.Label(tb, text="▲", font=("Arial", 20, "bold"),
                 fg=ORANGE, bg=PANEL).pack(side=tk.LEFT, padx=(10,2), pady=6)
        tk.Label(tb, text="VQD_CRAWLER",
                 font=("Arial", 13, "bold"), fg=WHITE, bg=PANEL).pack(side=tk.LEFT)
        tk.Label(tb, text="  Vigipirate Quadcopter Drone",
                 font=("Arial", 9), fg=GREY, bg=PANEL).pack(side=tk.LEFT, pady=4)

        bkw = dict(relief=tk.FLAT, cursor="hand2",
                   font=("Arial", 9, "bold"), padx=14, pady=6)
        self.btn_stop = tk.Button(tb, text="■  STOP", bg=BORDER, fg=GREY,
                                   state=tk.DISABLED,
                                   command=self._stop_crawl, **bkw)
        self.btn_stop.pack(side=tk.RIGHT, padx=4, pady=6)
        self.btn_run = tk.Button(tb, text="▶  RUN", bg=ORANGE, fg=BG,
                                  command=self._start_crawl, **bkw)
        self.btn_run.pack(side=tk.RIGHT, padx=4, pady=6)
        tk.Button(tb, text="↺", bg=PANEL, fg=WHITE,
                  relief=tk.FLAT, cursor="hand2", font=("Arial", 13),
                  padx=8, command=self._refresh_tree).pack(side=tk.RIGHT, padx=2)

        # Body
        body = tk.Frame(self, bg=BG)
        body.pack(fill=tk.BOTH, expand=True)

        # Left panel
        left = tk.Frame(body, bg=PANEL, width=210)
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)
        self._build_left(left)

        tk.Frame(body, bg=BORDER, width=1).pack(side=tk.LEFT, fill=tk.Y)

        # Right panel
        right = tk.Frame(body, bg=BG)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._build_right(right)

        # Status bar
        self._build_statusbar()

    # ── left tree ─────────────────────────────────────────────────────────────

    def _build_left(self, parent):
        tk.Label(parent, text="Database projects",
                 font=("Arial", 8), fg=GREY, bg=PANEL,
                 anchor="w", padx=6, pady=4).pack(fill=tk.X)
        tk.Frame(parent, bg=BORDER, height=1).pack(fill=tk.X)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("T.Treeview",
                         background=PANEL, foreground=WHITE,
                         fieldbackground=PANEL, borderwidth=0,
                         rowheight=20, font=("Arial", 9))
        style.configure("T.Treeview.Heading",
                         background=PANEL, foreground=ORANGE, borderwidth=0)
        style.map("T.Treeview",
                  background=[("selected", ORANGE)],
                  foreground=[("selected", BG)])

        tf = tk.Frame(parent, bg=PANEL)
        tf.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(tf, style="T.Treeview",
                                  show="tree", selectmode="browse")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        tk.Frame(parent, bg=BORDER, height=1).pack(fill=tk.X)
        tk.Label(parent, text="Web picture search",
                 font=("Arial", 8), fg=GREY, bg=PANEL,
                 anchor="w", padx=6, pady=4).pack(fill=tk.X)

        self.robot_tree = ttk.Treeview(parent, style="T.Treeview",
                                        show="tree", selectmode="browse", height=len(robot_names()))
        for r in robot_names():
            self.robot_tree.insert("", "end", text=f"  {r}", iid=r)
        self.robot_tree.pack(fill=tk.X, padx=2)
        self.robot_tree.bind("<<TreeviewSelect>>",
                              lambda e: self.var_robot.set(
                                  self.robot_tree.selection()[0])
                              if self.robot_tree.selection() else None)

    def _populate_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        arch = Path(self.archive_dir.get())
        root = self.tree.insert("", "end", text="My projects", open=True)
        for robot in robot_names():
            rn = self.tree.insert(root, "end", text=f"  {robot}",
                                   open=True, tags=("robot",))
            rd = arch / robot
            if rd.exists():
                for yd in sorted(rd.iterdir()):
                    if not yd.is_dir(): continue
                    n = len([f for f in yd.iterdir()
                              if f.suffix.lower() in IMAGE_EXT])
                    self.tree.insert(rn, "end",
                                      text=f"  {yd.name}  [{n}]",
                                      tags=("year",),
                                      values=(robot, yd.name))

    def _on_tree_select(self, event):
        sel = self.tree.selection()
        if not sel: return
        vals = self.tree.item(sel[0]).get("values", [])
        if len(vals) >= 2:
            robot, year = vals[0], str(vals[1])
            self.var_robot.set(robot)
            self.var_year.set(year)
            folder = Path(self.archive_dir.get()) / robot / year
            self.current_folder = folder
            self.thumb_grid.load_folder(folder)
            self.notebook.select(0)
            self._update_status_path(folder)

    def _refresh_tree(self):
        self._populate_tree()
        if self.current_folder:
            self.thumb_grid.load_folder(self.current_folder)

    # ── right tabs ────────────────────────────────────────────────────────────

    def _build_right(self, parent):
        style = ttk.Style()
        style.configure("VN.TNotebook", background=DARKER, borderwidth=0)
        style.configure("VN.TNotebook.Tab",
                         background=PANEL, foreground=GREY,
                         padding=[12, 5], font=("Arial", 9))
        style.map("VN.TNotebook.Tab",
                  background=[("selected", ORANGE)],
                  foreground=[("selected", BG)])

        self.notebook = ttk.Notebook(parent, style="VN.TNotebook")
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 0: thumbnails
        t0 = tk.Frame(self.notebook, bg=DARKER)
        self.notebook.add(t0, text="  Images  ")
        self.thumb_grid = ThumbnailGrid(t0)
        self.thumb_grid.pack(fill=tk.BOTH, expand=True)

        # Tab 1: settings
        t1 = tk.Frame(self.notebook, bg=PANEL)
        self.notebook.add(t1, text="  Settings  ")
        self._build_settings(t1)

        # Tab 2: log
        t2 = tk.Frame(self.notebook, bg=PANEL)
        self.notebook.add(t2, text="  Log  ")
        self._build_log(t2)

    def _build_settings(self, parent):
        pad = dict(padx=16, pady=7)

        def row(lbl, builder):
            f = tk.Frame(parent, bg=PANEL)
            f.pack(fill=tk.X, **pad)
            tk.Label(f, text=lbl, width=13, anchor="w",
                     fg=GREY, bg=PANEL, font=("Arial", 9)).pack(side=tk.LEFT)
            builder(f)

        self.var_robot = tk.StringVar(value=robot_names()[0])
        def b_robot(f):
            for v in robot_names():
                tk.Radiobutton(f, text=v, variable=self.var_robot, value=v,
                               fg=WHITE, bg=PANEL, selectcolor=DARKER,
                               activebackground=PANEL, activeforeground=ORANGE,
                               font=("Arial", 9)).pack(side=tk.LEFT, padx=6)
        row("Robot:", b_robot)

        self.var_year = tk.StringVar(value="2015")
        def b_year(f):
            ttk.Combobox(f, textvariable=self.var_year,
                         values=[str(y) for y in range(2012, datetime.now().year+1)],
                         width=8, state="readonly").pack(side=tk.LEFT)
        row("Year:", b_year)

        self.var_query = tk.StringVar(value="Venezuela gobierno Maduro 2015")
        def b_query(f):
            tk.Entry(f, textvariable=self.var_query, width=52,
                     bg=DARKER, fg=WHITE, insertbackground=WHITE,
                     relief=tk.FLAT, font=("Arial", 9),
                     highlightbackground=BORDER, highlightthickness=1
                     ).pack(side=tk.LEFT, ipady=4)
        row("Query:", b_query)

        self.var_bing   = tk.BooleanVar(value=True)
        self.var_flickr = tk.BooleanVar(value=True)
        self.var_google = tk.BooleanVar(value=True)
        self.var_imgur  = tk.BooleanVar(value=True)
        self.var_naver  = tk.BooleanVar(value=True)
        def b_sources(f):
            for lbl, var in [("Bing", self.var_bing),
                              ("Flickr", self.var_flickr),
                              ("Imgur", self.var_imgur),
                              ("Naver", self.var_naver),
                              ("Google", self.var_google)]:
                tk.Checkbutton(f, text=lbl, variable=var,
                               fg=WHITE, bg=PANEL, selectcolor=DARKER,
                               activebackground=PANEL, activeforeground=ORANGE,
                               font=("Arial", 9)).pack(side=tk.LEFT, padx=6)
        row("Sources:", b_sources)

        self.var_site  = tk.StringVar()
        self.var_depth = tk.StringVar(value="2")
        def b_site(f):
            tk.Entry(f, textvariable=self.var_site, width=38,
                     bg=DARKER, fg=WHITE, insertbackground=WHITE,
                     relief=tk.FLAT, font=("Arial", 9),
                     highlightbackground=BORDER, highlightthickness=1
                     ).pack(side=tk.LEFT, ipady=4)
            tk.Label(f, text="  depth:", fg=GREY, bg=PANEL,
                     font=("Arial", 9)).pack(side=tk.LEFT)
            ttk.Combobox(f, textvariable=self.var_depth,
                         values=["1","2","3","4"], width=3,
                         state="readonly").pack(side=tk.LEFT)
        row("Direct site:", b_site)

        self.var_max = tk.StringVar(value="200")
        def b_max(f):
            ttk.Combobox(f, textvariable=self.var_max,
                         values=["50","100","200","500","1000"],
                         width=8, state="readonly").pack(side=tk.LEFT)
        row("Max images:", b_max)

        tk.Frame(parent, bg=BORDER, height=1).pack(fill=tk.X, padx=16, pady=2)

        def b_batch(f):
            tk.Button(f, text="Run sources.json  (all robots, all years)",
                      bg=PANEL, fg=ORANGE, font=("Arial", 9),
                      relief=tk.FLAT, cursor="hand2",
                      highlightbackground=BORDER, highlightthickness=1,
                      command=self._run_batch).pack(side=tk.LEFT, ipady=3, ipadx=6)
        row("Batch:", b_batch)

        def b_arch(f):
            tk.Entry(f, textvariable=self.archive_dir, width=38,
                     bg=DARKER, fg=GREY, insertbackground=WHITE,
                     relief=tk.FLAT, font=("Arial", 9),
                     highlightbackground=BORDER, highlightthickness=1
                     ).pack(side=tk.LEFT, ipady=4)
            tk.Button(f, text="Browse", bg=PANEL, fg=WHITE,
                      font=("Arial", 9), relief=tk.FLAT,
                      highlightbackground=BORDER, highlightthickness=1,
                      command=self._browse_archive
                      ).pack(side=tk.LEFT, padx=4, ipady=3, ipadx=4)
        row("Archive dir:", b_arch)

    def _build_log(self, parent):
        self.log_text = scrolledtext.ScrolledText(
            parent, bg=DARKER, fg=WHITE, font=("Courier", 9),
            relief=tk.FLAT, insertbackground=WHITE, state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        for tag, col in [("info", WHITE), ("warn", YELLOW),
                         ("error", RED), ("saved", GREEN), ("header", ORANGE)]:
            self.log_text.tag_config(tag, foreground=col)
        tk.Button(parent, text="Clear Log", bg=PANEL, fg=GREY,
                  font=("Arial", 9), relief=tk.FLAT,
                  highlightbackground=BORDER, highlightthickness=1,
                  command=self._clear_log).pack(side=tk.RIGHT,
                                                padx=8, pady=4,
                                                ipady=2, ipadx=6)

    # ── status bar ────────────────────────────────────────────────────────────

    def _build_statusbar(self):
        bar = tk.Frame(self, bg="#111111", height=26)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        bar.pack_propagate(False)

        self.status_dot = tk.Label(bar, text="●", font=("Arial", 11),
                                    fg=GREY, bg="#111111")
        self.status_dot.pack(side=tk.LEFT, padx=8)
        self.status_label = tk.Label(bar, text="Ready",
                                      font=("Arial", 9), fg=GREY,
                                      bg="#111111", anchor="w")
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.files_label = tk.Label(bar, text="Files: 0, selected: 0",
                                     font=("Arial", 9), fg=GREY, bg="#111111")
        self.files_label.pack(side=tk.RIGHT, padx=12)

        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=100)
        self.progress.pack(side=tk.RIGHT, padx=8, pady=4)

        self.conn_label = tk.Label(bar, text="Monitor: connections: 0",
                                    font=("Arial", 9), fg=GREY, bg="#111111")
        self.conn_label.pack(side=tk.RIGHT, padx=12)

    def _update_status_path(self, folder: Path):
        imgs = ([f for f in folder.iterdir()
                 if f.suffix.lower() in IMAGE_EXT]
                if folder.exists() else [])
        self.files_label.config(text=f"Files: {len(imgs)}, selected: 0")
        self.status_label.config(text=str(folder))

    # ── crawl control ─────────────────────────────────────────────────────────

    def _start_crawl(self):
        if self.is_running: return
        robot  = self.var_robot.get()
        year   = self.var_year.get()
        query  = self.var_query.get().strip()
        site   = self.var_site.get().strip()
        depth  = int(self.var_depth.get())
        maximg = int(self.var_max.get())
        arch   = self.archive_dir.get().strip() or str(DEFAULT_ARCHIVE)
        sources = ([s for s, v in [("bing", self.var_bing),
                                    ("flickr", self.var_flickr),
                                    ("imgur", self.var_imgur),
                                    ("naver", self.var_naver),
                                    ("google", self.var_google)]
                    if v.get()])
        if not site and not query:
            messagebox.showerror("Missing input",
                                  "Enter a search query or direct site URL.")
            return
        _load_crawler().STOP.clear()
        self._set_running(True, f"Running: {robot} / {year}")
        self._log("="*60, "header")
        self._log(f"START  robot={robot}  year={year}  query={query or site}", "header")
        self._log("="*60, "header")
        self.notebook.select(2)
        self.crawl_thread = threading.Thread(
            target=run_crawler_inprocess,
            args=(robot, year, query, sources, site, depth,
                  maximg, arch, self._log_safe, self._done_safe),
            daemon=True)
        self.crawl_thread.start()

    def _run_batch(self):
        if self.is_running: return
        arch = self.archive_dir.get().strip() or str(DEFAULT_ARCHIVE)
        _load_crawler().STOP.clear()
        self._set_running(True, "Batch: sources.json")
        self._log("BATCH RUN — sources.json", "header")
        self.notebook.select(2)
        self.crawl_thread = threading.Thread(
            target=run_batch_inprocess,
            args=(arch, self._log_safe, self._done_safe),
            daemon=True)
        self.crawl_thread.start()

    def _stop_crawl(self):
        self._log("── Stop requested ──", "warn")
        _load_crawler().STOP.set()

    def _log_safe(self, msg, tag="info"):
        self._events.put((self._log, (msg, tag)))

    def _done_safe(self, code):
        self._events.put((self._on_done, (code,)))

    def _drain_events(self):
        """Crawl threads only queue messages; the window reads them here."""
        for _ in range(200):
            try:
                fn, args = self._events.get_nowait()
            except queue.Empty:
                break
            fn(*args)
        self.after(100, self._drain_events)

    def _on_done(self, code):
        self._set_running(False,
            "Finished" if code == 0 else "Error — see Log tab")
        self._populate_tree()
        if self.current_folder:
            self.thumb_grid.load_folder(self.current_folder)

    def _set_running(self, on: bool, status: str):
        self.is_running = on
        if on:
            self.btn_run.config(state=tk.DISABLED, bg=BORDER, fg=GREY)
            self.btn_stop.config(state=tk.NORMAL, bg=RED, fg=WHITE)
            self.status_dot.config(fg=GREEN)
            self.status_label.config(fg=GREEN, text=status)
            self.conn_label.config(text="Monitor: connections: 15")
            self.progress.start(12)
        else:
            self.btn_run.config(state=tk.NORMAL, bg=ORANGE, fg=BG)
            self.btn_stop.config(state=tk.DISABLED, bg=BORDER, fg=GREY)
            self.status_dot.config(fg=GREY)
            self.status_label.config(fg=GREY, text=status)
            self.conn_label.config(text="Monitor: connections: 0")
            self.progress.stop()

    # ── log ───────────────────────────────────────────────────────────────────

    def _log(self, text, tag="info"):
        self.log_text.config(state=tk.NORMAL)
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{ts}] {text}\n", tag)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        if tag in ("saved", "header"):
            self.status_label.config(text=text[:100])

    def _clear_log(self):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    # ── file actions ──────────────────────────────────────────────────────────

    def _browse_archive(self):
        p = filedialog.askdirectory(initialdir=self.archive_dir.get(),
                                     title="Select Archive Directory")
        if p:
            self.archive_dir.set(p)
            self._populate_tree()

    def _open_archive_folder(self):
        p = Path(self.archive_dir.get())
        p.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32": os.startfile(str(p))
            else:
                import subprocess
                subprocess.run(["open" if sys.platform=="darwin"
                                else "xdg-open", str(p)])
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _edit_sources(self):
        try:
            if sys.platform == "win32": os.startfile(str(SOURCES_JSON))
            else:
                import subprocess
                subprocess.run(["xdg-open", str(SOURCES_JSON)])
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _auto_refresh(self):
        if not self.is_running:
            self._populate_tree()
        self.after(5000, self._auto_refresh)

    # ── about ─────────────────────────────────────────────────────────────────

    def _open_config_editor(self):
        """Open the HTML config editor in the default browser."""
        import webbrowser
        editor = BASE_DIR / "VQD_CONFIG_EDITOR.html"
        if editor.exists():
            webbrowser.open(f"file:///{editor}")
        else:
            messagebox.showerror("Not found",
                f"VQD_CONFIG_EDITOR.html not found at:\n{editor}")

    def _generate_gallery(self):
        try:                       # in-process: works inside the .exe too
            index = _load_module("vqd_gallery").build(Path(self.archive_dir.get()))
            if index is None:
                messagebox.showinfo("Gallery", "No images yet. Run the crawler first.")
            else:
                messagebox.showinfo("Gallery", f"Gallery written to:\n{index}")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _serve_gallery(self):
        import webbrowser
        try:
            g = _load_module("vqd_gallery")
            archive = Path(self.archive_dir.get())
            if g.build(archive) is None:
                messagebox.showinfo("Gallery", "No images yet. Run the crawler first.")
                return
            if not getattr(self, "server", None):
                self.server = g.make_server(archive)
                threading.Thread(target=self.server.serve_forever, daemon=True).start()
            webbrowser.open(f"http://127.0.0.1:{self.server.server_port}/gallery/index.html")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _show_about(self):
        w = tk.Toplevel(self)
        w.title("About VQD_CRAWLER")
        w.configure(bg=BG)
        w.geometry("400x270")
        w.resizable(False, False)
        tk.Label(w, text="▲", font=("Arial", 40, "bold"),
                 fg=ORANGE, bg=BG).pack(pady=(20,4))
        tk.Label(w, text="VQD_CRAWLER v2.0",
                 font=("Arial", 13, "bold"), fg=WHITE, bg=BG).pack()
        tk.Label(w, text="Vigipirate Quadcopter Drone",
                 font=("Arial", 10), fg=GREY, bg=BG).pack()
        tk.Frame(w, bg=BORDER, height=1).pack(fill=tk.X, padx=40, pady=14)
        tk.Label(w,
                 text="Level II: Counter-Surveillance Image Archive\n"
                      "Miyö Van Stenis  ·  2026",
                 font=("Arial", 9), fg=GREY, bg=BG, justify=tk.CENTER).pack()
        tk.Button(w, text="Close", bg=ORANGE, fg=BG,
                  font=("Arial", 10, "bold"), relief=tk.FLAT,
                  command=w.destroy, width=10).pack(pady=16)


# ─── ENTRY ────────────────────────────────────────────────────────────────────

def main():
    app = VQDCrawlerApp()
    app.mainloop()

if __name__ == "__main__":
    main()
