"""
VQD Archive Inspector
Reads each year's metadata.txt and produces reports on the archive.
Use to verify collection, check sources, find duplicates.

Usage:
    python vqd_inspect.py --stats
    python vqd_inspect.py --list --robot gobierno --year 2015
    python vqd_inspect.py --sources           # show breakdown by source engine
    python vqd_inspect.py --duplicates        # find duplicate images by SHA256
    python vqd_inspect.py --export report.csv
"""

import os
import sys
import json
import csv
import argparse
import hashlib
from pathlib import Path
from collections import defaultdict
from datetime import datetime


BASE_DIR = Path(__file__).parent / "archive"


def load_all_metadata(robot=None, year=None):
    records = []
    if robot:
        robots = [robot]
    else:
        robots = sorted(d.name for d in BASE_DIR.iterdir()
                        if d.is_dir() and d.name not in ("logs", "gallery")) \
                 if BASE_DIR.exists() else []
    for r in robots:
        robot_dir = BASE_DIR / r
        if not robot_dir.exists():
            continue
        for year_dir in sorted(robot_dir.iterdir()):
            meta = year_dir / "metadata.txt"
            if not meta.exists() or (year and year_dir.name != str(year)):
                continue
            for line in meta.read_text(encoding="utf-8", errors="replace").splitlines():
                c = line.split(" | ")
                if len(c) < 5:
                    continue
                c += [""] * (7 - len(c))
                image = year_dir / c[1]
                records.append({
                    "robot": r, "year": year_dir.name, "collected_at": c[0],
                    "filename": c[1], "source_engine": c[2], "query": c[3],
                    "image_url": c[4], "source_page_url": c[5], "sha256": c[6],
                    "file_size_bytes": image.stat().st_size if image.exists() else 0,
                })
    return records


def cmd_stats(args):
    records = load_all_metadata(args.robot, args.year)
    print(f"\n VQD Archive — {len(records)} images total")
    print(f" Base directory: {BASE_DIR.resolve()}\n")

    by_robot_year = defaultdict(lambda: defaultdict(list))
    for r in records:
        by_robot_year[r.get("robot", "?")][str(r.get("year", "?"))].append(r)

    for robot in sorted(by_robot_year):
        print(f"  Robot: {robot}")
        for year in sorted(by_robot_year[robot]):
            imgs = by_robot_year[robot][year]
            size = sum(r.get("file_size_bytes", 0) for r in imgs)
            sources = set(r.get("source_engine", "?") for r in imgs)
            print(f"    {year}: {len(imgs):>4} images  "
                  f"{size/1024/1024:>6.1f} MB  "
                  f"sources: {', '.join(sorted(sources))}")
        print()


def cmd_sources(args):
    records = load_all_metadata(args.robot, args.year)
    by_source = defaultdict(list)
    for r in records:
        by_source[r.get("source_engine", "unknown")].append(r)

    print(f"\n VQD Archive — Source Breakdown ({len(records)} total)\n")
    for src in sorted(by_source, key=lambda s: -len(by_source[s])):
        imgs = by_source[src]
        size = sum(r.get("file_size_bytes", 0) for r in imgs)
        print(f"  {src:<30} {len(imgs):>4} images  {size/1024/1024:>6.1f} MB")
    print()


def cmd_list(args):
    records = load_all_metadata(args.robot, args.year)
    print(f"\n VQD Archive — File Listing\n")
    for r in records:
        print(f"  {r.get('robot','?'):12} {r.get('year','?')}  "
              f"{r.get('filename','?'):50}  "
              f"{r.get('source_engine','?'):20}  "
              f"{r.get('file_size_bytes',0)//1024:>5}KB")
    print(f"\n  Total: {len(records)} images\n")


def cmd_duplicates(args):
    records = load_all_metadata(args.robot, args.year)
    by_hash = defaultdict(list)
    for r in records:
        h = r.get("sha256")
        if h:
            by_hash[h].append(r)

    dupes = {h: recs for h, recs in by_hash.items() if len(recs) > 1}
    if not dupes:
        print(f"\n No duplicates found in {len(records)} images.\n")
        return

    print(f"\n VQD Archive — Duplicates ({len(dupes)} groups)\n")
    for h, recs in sorted(dupes.items()):
        print(f"  SHA256: {h[:16]}...")
        for r in recs:
            print(f"    {r.get('robot')}/{r.get('year')}/{r.get('filename')}  "
                  f"[{r.get('source_engine')}]")
    print()


def cmd_export(args):
    records = load_all_metadata(args.robot, args.year)
    output = Path(args.export)
    fields = [
        "robot", "year", "filename", "source_engine", "query",
        "image_url", "source_page_url", "file_size_bytes",
        "sha256", "collected_at"
    ]
    with open(output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    print(f"\n Exported {len(records)} records to {output}\n")


def main():
    parser = argparse.ArgumentParser(description="VQD Archive Inspector")
    parser.add_argument("--robot", type=str)
    parser.add_argument("--year", type=int)
    parser.add_argument("--stats", action="store_true")
    parser.add_argument("--sources", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--duplicates", action="store_true")
    parser.add_argument("--export", type=str, metavar="FILE.csv")
    parser.add_argument("--output", type=Path)

    args = parser.parse_args()

    global BASE_DIR
    if args.output:
        BASE_DIR = args.output

    if args.export:
        cmd_export(args)
    elif args.sources:
        cmd_sources(args)
    elif args.list:
        cmd_list(args)
    elif args.duplicates:
        cmd_duplicates(args)
    else:
        cmd_stats(args)


if __name__ == "__main__":
    main()
