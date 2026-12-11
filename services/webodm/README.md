# WebODM

WebODM ships its own launcher script and compose files, so it's installed from upstream rather than defined here.

## Install ✅

Installed from upstream in the home folder (not inside this repo):

```bash
tmux new -s webodm            # first start pulls several GB of images
cd ~
git clone --depth 1 https://github.com/OpenDroneMap/WebODM
cd WebODM
./webodm.sh start --detached
docker ps                     # webapp, worker, node-odx-1, db, broker
```

Web UI: `http://minimac:8000` (create the admin account on first visit).

- The compose warning `mount of type volume should not define bind option` is harmless.
- WebODM's own database stays inside Docker, so it doesn't clash with the PostGIS container on port 5432.
- Containers restart on their own after a reboot.

Project storage lives on the data drive (set once; nothing to migrate if no projects exist yet):

```bash
cd ~/WebODM
./webodm.sh stop
./webodm.sh start --detached --media-dir /srv/data/webodm
```

## Maintenance

| Command (from `~/WebODM`) | Does |
|---|---|
| `./webodm.sh update` | Update to the latest release |
| `./webodm.sh restart` | Restart if something hangs |
| `./webodm.sh stop` | Stop all WebODM containers |

## Settings for 16 GB RAM

| Option | Value | Why |
|---|---|---|
| `fast-orthophoto` | on (when only a map is needed) | Skips full 3D reconstruction |
| `feature-quality` | medium | Lower RAM use |
| `resize-to` | 2048 | Lower RAM use, small accuracy cost |
| `split` / `split-overlap` | e.g. 200 / 50 | Large flights in chunks |

Add a 16–32 GB swap file on the SSD so oversized jobs slow down instead of crashing.

## Workflow

Flight photos → Samba share (`/srv/drone/incoming`) → WebODM task → outputs saved to `/srv/drone/processed` → ArcGIS Pro / QGIS.

## Notes

- CPU-only on this hardware (Intel HD 4000; no CUDA).
- A second machine runs NodeODX as an extra processing node: see [docs/processing-nodes.md](../../docs/processing-nodes.md).
