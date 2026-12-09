# Design decisions

| Decision | Choice | Why |
|---|---|---|
| OS | Ubuntu Server 26.04 LTS | Current LTS (long support window), no desktop overhead, large community |
| Service runtime | Docker Compose | Reproducible; rebuild the whole stack from this repo |
| Spatial database | PostGIS | Open, spatial SQL, works with both QGIS and ArcGIS Pro |
| Photogrammetry | WebODM / OpenDroneMap | Free, scriptable, produces GIS-ready outputs |
| File sharing | Samba | Native on macOS and Windows; doubles as Time Machine target |
| Remote access | Tailscale | Encrypted, no open router ports |
| Data drive format | ext4 (not exFAT) | Journaling survives power loss; Linux permissions for Samba/Docker; symlinks |
| Disk layout | OS on internal drive; 2 TB USB 3 external for data | Server always boots the right OS; data separated from system; SSD swap later without touching data |
| Backups | pg_dump + rsync locally; rclone crypt → Google Drive off-site | 3-2-1 rule; encrypted before upload; raw data protected, outputs regenerable |

## Open questions
- Off-site plan if the Google student storage offer ends (paid plan or Backblaze B2)
- UPS model
- Internal SSD: buy when 2026 SSD prices settle (250–500 GB is enough)

## Lessons learned
- **Ubuntu Server installer LVM default** only allocates ~100 GB of the disk; unchecking LVM gives `/` the whole drive.
- **Bluetooth keyboards don't work** in the installer or reliably at the Mac boot picker; use a wired USB keyboard.
- **Xfinity:** DHCP reservations need the web Admin Tool at 10.0.0.1, which must first be enabled from the app.
- **Tailscale identity matters:** signing in with Google on one device and GitHub on another creates two separate tailnets.
- **`>>` vs `>`:** appending a phone key to `authorized_keys` with `>` would have wiped the laptop's key.
- **Docker group** only applies to new login sessions: after `usermod -aG docker`, log out and back in (check with `groups`).
- **SSH tunnel for headless OAuth:** `ssh -L 53682:localhost:53682 minimac` lets the laptop's browser finish rclone's Google login. Run it *from the laptop*, not from inside an existing minimac session.
- **rclone's shared Google client ID is being retired (2026):** create your own OAuth client (Desktop app) and **publish** the consent screen, or tokens expire every 7 days. Publishing required a homepage and privacy-policy URL plus an authorized domain.
- **exFAT drives from Windows/Mac** carry `$RECYCLE.BIN`, `System Volume Information` and `._*` metadata files; exclude them when copying.
- **Long jobs go in `tmux`**, so closing the laptop or dropping SSH doesn't kill them.
- **SSH keys made inside an app live in that app:** deleting the Termius account wiped the phone's private key. Fix: generate a new key on the phone and swap the line in `authorized_keys` from the laptop (password login is off, so the laptop is the way back in).
- **rclone's progress % is not the real total:** it only queues ~10,000 files at a time (`--max-backlog`), so with many files both counts grow together and the % and ETA run optimistic. Compare `df -h` on the source with `rclone size` on the remote for the true remainder.
- **Many small files upload slowly to Google Drive:** each file costs API calls, and Google limits new files per second. Archive folders of small files (`tar`) before big uploads, and use more `--transfers`.
- **Google Drive caps uploads at 750 GB/day:** `--bwlimit 8.5M` stays under it, and `--drive-stop-on-upload-limit` stops cleanly instead of retrying all day.
- **Use `apt --no-install-recommends`** for Cockpit and smartmontools: recommended extras include NetworkManager and a mail server.
- **Cockpit on a phone** logs out whenever Safari is backgrounded (the session is tied to a live connection). Save the login in Passwords; use Termius for quick checks.
- **Password managers want a dotted domain:** Apple Passwords rejects `minimac` and `smb://` in the Website field. Use the Tailscale MagicDNS name (`minimac.<tailnet>.ts.net`) so Safari autofills WebODM and Cockpit logins.
- **USB 3 UAS + Seagate drives:** long reads worked, but formatting knocked the drive offline (`uas_eh_abort_handler`, then `Device offlined`). The fix is a `usb-storage` quirk that turns off UAS for that drive (see install step 3). Never write fstab entries for a drive until it formats cleanly.
- **Accented folder names can duplicate in Google Drive:** macOS uploads use one Unicode form (NFD) and Linux uses another (NFC), so a folder like "Café" can exist twice. `rclone check` just reports "Duplicate directory found"; merge them later with `rclone dedupe` (dry-run first).
- **Ubuntu leaves the Mac mini's fan at minimum:** with no fan control, it stayed at 1,800 RPM while WebODM pushed the cores to 84–86 °C. `mbpfan` with a lower ramp (65–80 °C) brought it to about 70 °C at about 3,450 RPM.
