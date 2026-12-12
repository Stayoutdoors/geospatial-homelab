#!/usr/bin/env python3
"""Send a folder of photos to WebODM as a new task, straight from the server.

Why: the WebODM web page uploads photos from the computer running the
browser. When that computer is far away (say, on Starlink), every photo
crosses the slow link, sometimes twice. Run this on the server instead and
the photos go from local disk to WebODM, then over the home network to the
processing node. The task shows up in the web UI as normal.

How it works (the same steps the web page does):
  1. Log in and get a token          POST /api/token-auth/
  2. Find the project and the node   GET  /api/projects/, /api/processingnodes/
  3. Create an empty "partial" task  POST /api/projects/<p>/tasks/
  4. Upload the photos one by one    POST /api/projects/<p>/tasks/<t>/upload/
  5. Commit, so processing starts    POST /api/projects/<p>/tasks/<t>/commit/

Needs: Python 3.9+. Standard library only, nothing to install.

Login: set WEBODM_USER and WEBODM_PASSWORD, or the script asks for them
(the password is typed hidden and never saved).

Examples:
  scripts/webodm_submit.py /srv/drone/incoming/my-site-nadir --preset fast-ortho --no-resize
  scripts/webodm_submit.py /srv/drone/incoming/my-site-3d --preset 3d-ultra --resize 2048
  scripts/webodm_submit.py PHOTOS --option dsm=true --option pc-quality=high
"""

import argparse
import getpass
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

# Preset option sets. Each option is a {"name", "value"} pair, the format
# WebODM's API expects. "default" sends no options, so ODM's defaults apply.
# Note: WebODM rejects any option whose value is false/0/empty ("Invalid
# options"). Off is already ODM's default for on/off flags, so just leave
# those out (auto-boundary is off unless you turn it on).
PRESETS = {
    "default": [],
    "fast-ortho": [{"name": "fast-orthophoto", "value": True}],
    # What worked for the Mare Island 3D model:
    "3d-ultra": [
        {"name": "feature-quality", "value": "ultra"},
        {"name": "min-num-features", "value": 16000},
    ],
}

PHOTO_TYPES = {".jpg", ".jpeg", ".tif", ".tiff", ".png", ".dng"}


# --- Small HTTP helpers -------------------------------------------------------

def api(base, path, token=None, data=None, method=None):
    """Call a WebODM API endpoint with a JSON body and return the JSON reply."""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"JWT {token}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read() or "null")
    except urllib.error.HTTPError as e:
        sys.exit(f"WebODM said {e.code} for {path}: {e.read().decode()[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"Can't reach WebODM at {base}: {e.reason}")


def upload_file(base, path, token, photo: Path):
    """Upload one photo as a multipart form, the way a browser sends a file.

    A multipart body is the file's bytes wrapped between "boundary" lines,
    with a small header saying the field name and file name.
    """
    boundary = uuid.uuid4().hex
    mime = mimetypes.guess_type(photo.name)[0] or "application/octet-stream"
    head = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="images"; filename="{photo.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    body = head + photo.read_bytes() + tail
    req = urllib.request.Request(
        base + path, data=body, method="POST",
        headers={"Authorization": f"JWT {token}",
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        resp.read()


# --- Lookups ------------------------------------------------------------------

def find_or_create_project(base, token, name):
    """Return the id of the project with this name, creating it if needed."""
    for p in api(base, "/api/projects/", token):
        if p["name"] == name:
            return p["id"]
    print(f"Creating project '{name}'")
    return api(base, "/api/projects/", token, {"name": name})["id"]


def find_node(base, token, name):
    """Return the id of the processing node whose label or hostname matches."""
    nodes = api(base, "/api/processingnodes/", token)
    for n in nodes:
        if name in (n.get("label"), n.get("hostname")):
            if not n.get("online"):
                sys.exit(f"Processing node '{name}' is offline.")
            return n["id"]
    known = ", ".join(str(n.get("label") or n.get("hostname")) for n in nodes)
    sys.exit(f"No processing node named '{name}'. Known nodes: {known}")


def parse_option(text):
    """Turn "key=value" into {"name": key, "value": value} with a sensible type."""
    key, _, value = text.partition("=")
    try:
        value = json.loads(value)   # "true" -> True, "16000" -> 16000
    except ValueError:
        pass                        # anything else stays text, e.g. "ultra"
    return {"name": key, "value": value}


# --- Main -----------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="folder of photos to process")
    parser.add_argument("--name", help="task name (default: the folder name)")
    parser.add_argument("--project", default="Drone Projects",
                        help="WebODM project to add the task to (made if missing)")
    parser.add_argument("--node", default="HP_Geobot", help="processing node label")
    parser.add_argument("--preset", choices=PRESETS, default="default")
    parser.add_argument("--option", action="append", default=[], metavar="KEY=VALUE",
                        help="extra ODM option, can repeat (e.g. dsm=true)")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--resize", type=int, default=2048, help="resize photos to this many px (default 2048)")
    size.add_argument("--no-resize", action="store_true", help="keep full resolution")
    parser.add_argument("--url", default=os.environ.get("WEBODM_URL", "http://localhost:8000"))
    args = parser.parse_args()

    # 1. Gather the photos
    photos = sorted(p for p in args.folder.iterdir() if p.suffix.lower() in PHOTO_TYPES)
    if len(photos) < 2:
        sys.exit(f"Found {len(photos)} photos in {args.folder}; WebODM needs at least 2.")
    total_mb = sum(p.stat().st_size for p in photos) / 1e6
    print(f"{len(photos)} photos, {total_mb:,.0f} MB")

    # 2. Log in. The token is like a temporary pass sent with every request.
    user = os.environ.get("WEBODM_USER") or input("WebODM username: ")
    password = os.environ.get("WEBODM_PASSWORD") or getpass.getpass("WebODM password: ")
    token = api(args.url, "/api/token-auth/", data={"username": user, "password": password})["token"]

    # 3. Work out where the task goes and how to run it
    project_id = find_or_create_project(args.url, token, args.project)
    node_id = find_node(args.url, token, args.node)
    options = PRESETS[args.preset] + [parse_option(o) for o in args.option]
    # Drop false/0/empty values: WebODM refuses them, and off is the default.
    options = [o for o in options if o["value"]]

    task_info = {
        "name": args.name or args.folder.resolve().name,
        "options": options,
        "processing_node": node_id,
        "auto_processing_node": False,
        "partial": True,            # "photos are coming in separate requests"
    }
    if not args.no_resize:
        task_info["resize_to"] = args.resize   # WebODM resizes before sending to the node

    # 4. Create the empty task, then upload each photo into it
    task = api(args.url, f"/api/projects/{project_id}/tasks/", token, task_info)
    task_path = f"/api/projects/{project_id}/tasks/{task['id']}"
    print(f"Task '{task_info['name']}' created; uploading...")

    start = time.time()
    for i, photo in enumerate(photos, 1):
        for attempt in range(3):              # retry a couple of times on a hiccup
            try:
                upload_file(args.url, f"{task_path}/upload/", token, photo)
                break
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt == 2:
                    sys.exit(f"Upload of {photo.name} failed: {e}. The task is left "
                             f"unfinished; remove it in the web UI and run again.")
                time.sleep(5)
        print(f"\r  {i}/{len(photos)} uploaded", end="", flush=True)
    print(f"  ({time.time() - start:.0f} s)")

    # 5. Commit: tells WebODM all photos are in, so it can start processing
    api(args.url, f"{task_path}/commit/", token, {})
    print(f"Committed. Processing on {args.node}; follow it at {args.url}")


if __name__ == "__main__":
    main()
