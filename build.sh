#!/bin/bash
# VQD_CRAWLER - Build Script for macOS and Linux
# Vigipirate Quadcopter Drone - Counter-Surveillance Image Archive
# github.com/Miyitus/VQD_CrawlerV2.0

set -e

echo ""
echo " VQD_CRAWLER - Vigipirate Quadcopter Drone"
echo " Build script - macOS / Linux"
echo ""

# ── Find Python ──────────────────────────────────────────────────────
PYTHON=""
for cmd in python3.12 python3.11 python3.10 python3.9 python3; do
    if command -v "$cmd" &>/dev/null; then
        VER=$("$cmd" -c "import sys; print(sys.version_info[:2])")
        if [[ "$VER" != "(3, 13)" && "$VER" != "(3, 14)" ]]; then
            PYTHON="$cmd"
            break
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    echo "[ERROR] Python 3.9-3.12 not found."
    echo "Install: https://www.python.org/downloads/"
    echo "On macOS: brew install python@3.11"
    echo "On Ubuntu: sudo apt install python3.11 python3.11-tk"
    exit 1
fi

echo "[OK] Python: $PYTHON ($($PYTHON --version))"
echo ""

# ── Install dependencies ─────────────────────────────────────────────
echo "[1/4] Installing dependencies..."
$PYTHON -m pip install \
    "pyinstaller==5.13.2" \
    "packaging==23.1" "setuptools<81" \
    requests \
    beautifulsoup4 \
    Pillow \
    lxml \
    icrawler \
    charset-normalizer \
    --upgrade --quiet

echo "Done."
echo ""

# ── Verify tkinter (required for GUI) ────────────────────────────────
echo "[2/4] Checking tkinter..."
if ! $PYTHON -c "import tkinter" &>/dev/null; then
    echo "[ERROR] tkinter not found."
    echo "On Ubuntu/Debian: sudo apt install python3-tk"
    echo "On Fedora: sudo dnf install python3-tkinter"
    echo "On macOS: brew install python-tk@3.11"
    exit 1
fi
echo "Done."
echo ""

# ── Clean ────────────────────────────────────────────────────────────
echo "[3/4] Cleaning previous build..."
rm -rf dist/VQD_CRAWLER build/VQD_CRAWLER
echo "Done."
echo ""

# ── Build ────────────────────────────────────────────────────────────
echo "[4/4] Building VQD_CRAWLER..."
echo "This takes 2-4 minutes."
echo ""
$PYTHON -m PyInstaller VQD_CRAWLER.spec --noconfirm --clean

if [ ! -f "dist/VQD_CRAWLER/VQD_CRAWLER" ]; then
    echo "[ERROR] Build failed. Check output above."
    exit 1
fi

# Copy editable files
[ -f sources.json ] && cp sources.json dist/VQD_CRAWLER/sources.json
[ -f VQD_CONFIG_EDITOR.html ] && cp VQD_CONFIG_EDITOR.html dist/VQD_CRAWLER/VQD_CONFIG_EDITOR.html

echo ""
echo "===================================================================="
echo " BUILD COMPLETE"
echo ""
echo " Launch:  ./dist/VQD_CRAWLER/VQD_CRAWLER"
echo " Keywords: dist/VQD_CRAWLER/sources.json"
echo "===================================================================="
echo ""
