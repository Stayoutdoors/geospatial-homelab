#!/usr/bin/env python3
"""Sort a folder of DJI drone photos by camera angle, for WebODM.

Why: photogrammetry struggles when nadir (straight-down), oblique and
near-horizontal photos are mixed in one task. The near-horizontal ones match
badly and smear the orthophoto. Splitting the photos by gimbal pitch fixes it.

What it does:
  1. Reads gimbal pitch and height from each photo's EXIF/XMP (via exiftool).
  2. Writes a CSV of those values, so you can open it in QGIS or a spreadsheet.
  3. Prints how many photos fall in each angle group.
  4. Hard-links the photos into two sibling folders:
       <folder>-nadir : pitch <= --nadir-max             -> WebODM Fast Orthophoto
       <folder>-3d    : pitch <= --oblique-max and
                        height >= --min-height           -> WebODM Default (3D)
     (The 3D set includes the nadir shots too: they help the model.)

Hard links are a second name for the same file on disk, so they take no extra
space, and the original photos are never changed.

Needs: Python 3.9+ and exiftool (sudo apt install -y libimage-exiftool-perl).
Nothing else to install.

Examples:
  scripts/split_by_angle.py /srv/drone/incoming/my-site --dry-run
  scripts/split_by_angle.py /srv/drone/incoming/my-site
  scripts/split_by_angle.py /srv/drone/incoming/my-site --nadir-max -75 --min-height 5
"""

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def read_exif(folder: Path) -> list[dict]:
    """Run exiftool once over the whole folder and return one dict per photo.

    -json : output JSON, which Python's json module reads directly
    -n    : numbers as numbers (e.g. 7.8, not "+7.80 m")
    -ext  : only .jpg/.JPG files (the case doesn't matter)
    The -Tag names pick which values exiftool returns. DJI drones store the
    gimbal pitch and the height above takeoff in XMP tags with these names.
    """
    cmd = [
        "exiftool", "-json", "-n", "-q", "-ext", "jpg",
        "-FileName", "-GimbalPitchDegree", "-RelativeAltitude",
        "-GPSLatitude", "-GPSLongitude",
        str(folder),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    # exiftool exits non-zero for minor warnings, so check the output instead.
    if not result.stdout.strip():
        sys.exit(f"exiftool returned nothing for {folder}:\n{result.stderr}")
    return json.loads(result.stdout)


def to_number(value):
    """Turn an EXIF value into a float, or None if it is missing or not a number.

    DJI writes some values with a plus sign, like "+7.80". JSON has no plus
    sign on numbers, so exiftool hands those over as text. float() reads them.
    """
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def classify(photo: dict, nadir_max: float, oblique_max: float) -> str:
    """Name the angle group of one photo from its gimbal pitch.

    Pitch is in degrees: 0 is level with the horizon, -90 is straight down.
    So a more negative number means the camera points further down.
    """
    pitch = photo["GimbalPitchDegree"]
    if pitch is None:
        return "no pitch"          # not a DJI photo, or the tag is missing
    if pitch <= nadir_max:
        return "nadir"
    if pitch <= oblique_max:
        return "oblique"
    return "near-horizontal"


def link_into(photos: list[dict], src: Path, dest: Path) -> int:
    """Hard-link each photo from src into dest. Safe to run again."""
    dest.mkdir(exist_ok=True)
    for photo in photos:
        target = dest / photo["FileName"]
        if target.exists():
            target.unlink()        # replace an old link from an earlier run
        os.link(src / photo["FileName"], target)
    return len(photos)


def main() -> None:
    # --- 1. Command-line options -------------------------------------------
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="folder of drone photos")
    parser.add_argument("--nadir-max", type=float, default=-70,
                        help="pitch at or below this is nadir (default -70)")
    parser.add_argument("--oblique-max", type=float, default=-15,
                        help="pitch above this is near-horizontal (default -15)")
    parser.add_argument("--min-height", type=float, default=3,
                        help="metres above takeoff for the 3D set (default 3)")
    parser.add_argument("--csv", type=Path,
                        help="where to write the CSV (default ~/<folder>-exif.csv)")
    parser.add_argument("--dry-run", action="store_true",
                        help="print counts only; make no folders")
    args = parser.parse_args()

    src = args.folder.resolve()
    if not src.is_dir():
        sys.exit(f"Not a folder: {src}")
    if shutil.which("exiftool") is None:
        sys.exit("exiftool not found: sudo apt install -y libimage-exiftool-perl")

    # --- 2. Read EXIF and add an angle group to each photo -----------------
    photos = read_exif(src)
    for p in photos:
        # Clean the numeric fields first, so the comparisons below work.
        for key in ("GimbalPitchDegree", "RelativeAltitude"):
            p[key] = to_number(p.get(key))
        p["Group"] = classify(p, args.nadir_max, args.oblique_max)

    # --- 3. Save the CSV ----------------------------------------------------
    csv_path = args.csv or Path.home() / f"{src.name}-exif.csv"
    columns = ["FileName", "GimbalPitchDegree", "RelativeAltitude",
               "GPSLatitude", "GPSLongitude", "Group"]
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(photos, key=lambda p: p["FileName"]))
    print(f"EXIF written to {csv_path}")

    # --- 4. Pick the two sets -----------------------------------------------
    nadir_set = [p for p in photos if p["Group"] == "nadir"]
    set_3d = [p for p in photos
              if p["Group"] in ("nadir", "oblique")
              and (p["RelativeAltitude"] or 0) >= args.min_height]

    # --- 5. Print the counts ------------------------------------------------
    print(f"{len(photos)} photos")
    for group in ("nadir", "oblique", "near-horizontal", "no pitch"):
        count = sum(1 for p in photos if p["Group"] == group)
        if count:
            print(f"  {group:<16} {count}")
    print(f"Nadir set: {len(nadir_set)}   "
          f"3D set (pitch <= {args.oblique_max:g}, height >= {args.min_height:g} m): {len(set_3d)}")

    if args.dry_run:
        print("Dry run: no folders made.")
        return

    # --- 6. Hard-link the sets into sibling folders -------------------------
    for name, subset in (("nadir", nadir_set), ("3d", set_3d)):
        dest = src.parent / f"{src.name}-{name}"
        print(f"{dest}: {link_into(subset, src, dest)} photos")


if __name__ == "__main__":
    main()
