# Geospatial Homelab

An always-on home server for drone photogrammetry, spatial data, and network services, built on a repurposed 2012 Mac mini.

## What it does

- **PostGIS:** central spatial database for QGIS and ArcGIS Pro
- **WebODM:** turns drone imagery into orthophotos, DEMs, and point clouds
- **Samba:** shared drive for flight data and outputs; Time Machine target
- **Pi-hole:** network-wide DNS ad and tracker blocking
- **Tailscale:** secure remote access from anywhere, no open ports

## Projects built on it

- **[Mare Island Abandoned Building 3D Model](https://github.com/Stayoutdoors/Mare-Island-Bando-3D-Model):** an orthophoto and textured 3D model of an abandoned building, processed in WebODM on this server ([interactive viewer](https://stayoutdoors.github.io/Mare-Island-Bando-3D-Model/)).

## Architecture

```
 Mac laptop    Windows (ArcGIS Pro)    Field laptop    Other devices
     │                │                     │                │
     └────────────────┴──────────┬──────────┴────────────────┘
                                 │  LAN / Tailscale
                ┌────────────────┴────────────────┐
                │   Mac mini · Ubuntu + Docker    │
                │  PostGIS · Samba · WebODM ·     │
                │  Pi-hole                        │
                └─────────────────────────────────┘
```

**Data flow:** flight photos → Samba share → WebODM → orthophoto / DEM → PostGIS + ArcGIS Pro / QGIS

## Hardware

| Part | Spec |
|---|---|
| Machine | Mac mini, Late 2012 (Macmini6,1), hostname `minimac` |
| CPU | Intel Core i5-3210M, 2.5 GHz, 2 cores / 4 threads |
| RAM | 16 GB DDR3L-1600 (2× 8 GB; upgraded from 4 GB) |
| GPU | Intel HD Graphics 4000 (no CUDA) |
| System drive | Stock 500 GB 5400 rpm HDD (SATA SSD upgrade planned) |
| Bulk storage | 2 TB USB 3 external (ext4, `/srv/data`) |

## Repo layout

```
docs/        install guide, processing nodes, design decisions
services/    one folder per service (compose files, config examples)
scripts/     backups and automation
.env.example variable names only; copy to .env (gitignored)
```

## Quick start

See [docs/install.md](docs/install.md).

## Status

- [x] Hardware upgrades (RAM)
- [x] Ubuntu Server 26.04 LTS installed (headless, key-only SSH, auto security updates, power-on after outage, reserved IP)
- [x] Docker + Tailscale (Mac + phone on the tailnet)
- [x] 2 TB external drive mounted at `/srv/data` (ext4, UAS disabled for stability)
- [x] PostGIS (db `gis`, PostGIS 3.4 / PostgreSQL 16)
- [x] rclone connected to Google Drive (own OAuth client)
- [x] Samba (drone + Time Machine shares)
- [x] Pi-hole (running; per-device DNS + Tailscale DNS)
- [x] WebODM (project storage on `/srv/data/webodm`)
- [x] Cockpit web dashboard
- [x] Fan control (mbpfan; cores ~70 °C under WebODM load instead of 84–86 °C)
- [x] Gigabit wired LAN between machines (926 Mbit/s with iperf3); `.local` names via avahi
- [x] HP laptop (Windows) as a WebODM processing node: NodeODX in Docker Desktop, about 3–4× the Mac mini's speed ([docs/processing-nodes.md](docs/processing-nodes.md))
- [ ] ClusterODX (formerly ClusterODM) on the Mac mini, with a NodeODX node on the HP laptop, so both share WebODM processing
- [ ] Backups (local + off-site): **in progress**. Script and guide are written; server setup is next.

## License

[MIT](LICENSE)
