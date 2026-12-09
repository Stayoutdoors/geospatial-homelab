# Install guide

Target: Mac mini (Late 2012) → Ubuntu Server 26.04 LTS, headless.

## 0. Hardware prep
- [x] Record specs from macOS (i5-3210M, 4 GB, OS X 10.10.2)
- [x] Upgrade RAM to 16 GB (2× 8 GB DDR3L-1600 SO-DIMM; Timetec kit, ~$38)
- [x] Copy anything worth keeping off the internal drive (install wipes it)
- [ ] Copy anything worth keeping off the 2 TB external (reformat wipes it)
- [ ] Later: replace internal HDD with a 250–500 GB SATA SSD (reinstall)

**Disk layout:** Ubuntu + Docker + PostGIS on the internal drive; 2 TB USB 3 external for imagery, outputs, file share and local backups.

## 1. Ubuntu Server ✅
1. Flash the **Server** ISO (`…live-server-amd64.iso`, ~3 GB) to a USB stick with balenaEtcher. The Desktop ISO is ~6 GB, so check the size.
2. Connect Ethernet, HDMI and a **wired USB keyboard** (Bluetooth won't work in the installer; no mouse needed). Unplug the external drive.
3. Hold **Option** (Alt on a PC keyboard) at power-on → **EFI Boot** → *Try or Install Ubuntu Server*. The installer can take a few minutes to appear on this hardware.
   - If it hangs on a black screen: press `e` at the menu, add ` nomodeset` before `---` on the `linux` line, Ctrl+X.
4. Installer choices:
   - Type: **Ubuntu Server** (not minimized); no third-party drivers
   - Network: DHCP is fine; note the IP
   - Storage: *Use an entire disk* → internal Apple HDD → **uncheck "Set up this disk as an LVM group"** (otherwise only ~100 GB of the disk is used)
   - Server name: `minimac`
   - Ubuntu Pro: skip
   - **☑ Install OpenSSH server**
   - Featured snaps: none (Docker gets installed the official way later)
5. Reboot, remove USB, then from the laptop: `ssh USERNAME@<server-ip>`

### Reserve the IP (Xfinity gateway)
The Xfinity app can't do DHCP reservations; the web Admin Tool can.
1. Xfinity app → WiFi → View WiFi equipment → Advanced settings → Gateway Admin Tool → enable access.
2. Browse to `http://10.0.0.1`, log in as `admin`.
3. Connected Devices → Devices → `minimac` → Edit → **Reserved IP**.
4. If it fails, move the DHCP start address above the reserved IP (Gateway → Connection → Local IP Network).
5. Disable Admin Tool access again afterward.

### SSH keys, then disable passwords
On each client (Mac):
```bash
ssh-keygen -t ed25519 -C "laptop"
ssh-copy-id USERNAME@<server-ip>
```
`~/.ssh/config` on the Mac:
```
Host minimac
  HostName minimac        # Tailscale MagicDNS; works anywhere
  User USERNAME
  UseKeychain yes
  AddKeysToAgent yes
```
Phone (Termius): Keychain → Generate ED25519 key → append its **public** key on the server:
```bash
echo "ssh-ed25519 AAAA… phone" >> ~/.ssh/authorized_keys   # >> appends; > would overwrite
```
Once key logins work from every client, turn off password logins:
```bash
echo -e "PasswordAuthentication no\nKbdInteractiveAuthentication no" | sudo tee /etc/ssh/sshd_config.d/00-keys-only.conf
sudo sshd -t && sudo systemctl restart ssh
```
Test from a **new** terminal before closing the old one. Local console login still works if locked out.

## 2. Base setup ✅
```bash
sudo apt update && sudo apt full-upgrade -y
sudo timedatectl set-timezone America/Los_Angeles
sudo apt install -y unattended-upgrades git rsync htop
sudo dpkg-reconfigure -plow unattended-upgrades
cat /sys/class/net/*/speed; free -h; df -h /     # expect 1000, ~15 GiB, ~450 GB
sudo reboot
```

### Power on after outage
Install the oneshot unit from this repo so the setting is re-applied every boot:
```bash
sudo cp systemd/autopoweron.service /etc/systemd/system/
sudo systemctl enable --now autopoweron.service
```

### Fan control (mbpfan)
Ubuntu doesn't drive the Mac mini's fan on its own: it sits at its 1,800 RPM minimum even under full load (cores reached 84–86 °C during a WebODM run). `mbpfan` reads the CPU temperature and ramps the fan up.
```bash
sudo apt install -y mbpfan lm-sensors
sudo systemctl enable --now mbpfan
cat /sys/devices/platform/applesmc.768/fan1_min /sys/devices/platform/applesmc.768/fan1_max   # 1800 / 5500 on this machine
```
Tune it to react earlier than the defaults (keep a copy of the original):
```bash
sudo cp /etc/mbpfan.conf /etc/mbpfan.conf.orig
sudo tee /etc/mbpfan.conf > /dev/null <<'EOF'
[general]
min_fan1_speed = 1800
max_fan1_speed = 5500
low_temp = 55
high_temp = 65
max_temp = 80
polling_interval = 1
EOF
sudo systemctl restart mbpfan
```
Fan idles below 55 °C, ramps between 65 and 80 °C, and runs flat out at 80 °C. Check it under load with `watch -n 2 sensors`. Result during a WebODM run: about 70 °C at about 3,450 RPM, down from 84–86 °C at 1,800 RPM.

## 3. External storage drive (2 TB, USB 3)
Plug into a USB 3 port, then identify it (likely `/dev/sdb`, so check size and model carefully):
```bash
lsblk -o NAME,SIZE,MODEL,FSTYPE,MOUNTPOINT
```
If the drive already holds files, copy them somewhere else first and confirm the copy before formatting, for example:
```bash
rclone copy /mnt/olddrive remote:folder -P
rclone check /mnt/olddrive remote:folder --one-way --size-only --fast-list   # wait for "0 differences found"
```
**If writes fail with `Input/output error`** and `dmesg` shows `uas_eh_abort_handler` / `Device offlined`, the USB 3 UAS driver is clashing with the drive (common with Seagate). Unplug and replug the drive, then force the plain `usb-storage` driver for it:
```bash
lsusb                      # note the drive's ID, e.g. 0bc2:XXXX
echo "options usb-storage quirks=0bc2:XXXX:u" | sudo tee /etc/modprobe.d/disable-uas.conf
sudo update-initramfs -u && sudo reboot
lsusb -t                   # should now show Driver=usb-storage
```

Drive letters (`sda`, `sdb`) can swap between boots, so run `lsblk` right before any disk command and use the letter it shows *now*.

Format as ext4 (**erases the drive**):
```bash
sudo parted /dev/sdX --script mklabel gpt mkpart data ext4 0% 100%
sudo mkfs.ext4 -L data /dev/sdX1
sudo mkdir -p /srv/data
sudo blkid /dev/sdX1          # copy the UUID
```
Add to `/etc/fstab` (`nofail` lets the server boot if the drive is unplugged):
```
UUID=<uuid>  /srv/data  ext4  defaults,nofail,x-systemd.device-timeout=10  0  2
```
```bash
sudo mount -a
sudo mkdir -p /srv/data/{drone/incoming,drone/processed,backups,timemachine,webodm}
sudo chown -R $USER:$USER /srv/data
sudo ln -s /srv/data/drone /srv/drone
sudo ln -s /srv/data/backups /srv/backups
sudo ln -s /srv/data/timemachine /srv/timemachine
```
Optional for a data-only drive: shrink ext4's 5% root reserve to 1% (about 75 GB back on 2 TB):
```bash
sudo tune2fs -m 1 /dev/sdX1
```
Check whether the drive spins down on its own: `sudo hdparm -C /dev/sdX` after ~30 idle minutes (`standby` = asleep). If it never sleeps, use `hd-idle` with a 20–30 minute timeout.

## 4. Docker ✅
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # then log out and back in
docker run --rm hello-world
```
"permission denied … docker.sock" right after install just means you haven't logged out/in yet. Rootless mode isn't needed on a single-user server.

## 5. Tailscale ✅
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up            # open the printed link, sign in
```
- Install Tailscale on every client (Mac laptop, phone; next: Windows PC, field laptop) and sign in with the **same identity provider and account**; Google and GitHub logins create separate tailnets.
- macOS: approve the system extension (System Settings → General → Login Items & Extensions → Network Extensions).
- iPhone: VPN On Demand → Always on Wi-Fi + Cellular. The VPN icon may not show in the status bar on Face ID iPhones; check Settings → VPN.
- Admin console → `minimac` → **Disable key expiry** (keep expiry on for laptops/phones).
- Test: `tailscale status`, `tailscale ping <device>`.

## 6. Repo + secrets
The repo is private, so give the server a **read-only deploy key**:
```bash
ssh-keygen -t ed25519 -C "minimac-deploy" -f ~/.ssh/github_deploy -N ""
cat ~/.ssh/github_deploy.pub
```
GitHub → repo → Settings → Deploy keys → Add deploy key → paste, leave "Allow write access" **unchecked**.
```bash
cat >> ~/.ssh/config <<'CFG'
Host github.com
  IdentityFile ~/.ssh/github_deploy
  IdentitiesOnly yes
CFG
git clone git@github.com:Stayoutdoors/geospatial-homelab.git ~/geospatial-homelab
cd ~/geospatial-homelab
cp .env.example .env && chmod 600 .env
openssl rand -base64 24    # use output as passwords in .env
nano .env
```

## 7. Services (in this order)
1. **PostGIS**: `cd services/postgis && docker compose up -d`
2. **Samba** (shares live on `/srv/data`, so do step 3 first):
   ```bash
   sudo apt install -y samba
   sudo smbpasswd -a USERNAME   # separate from the Linux password; generate it in a password manager and paste
   ```
   Then append the shares from `services/samba/smb.conf.example` to `/etc/samba/smb.conf` (with `sudo tee -a`), check and restart:
   ```bash
   testparm -s > /dev/null && sudo systemctl restart smbd && echo OK
   smbclient //localhost/drone -U USERNAME -c ls   # test a share from the server itself
   ```
   Mount one share at a time the first time you connect from a Mac. Connect with `smb://minimac` (Mac/iPhone) or `\\minimac` (Windows).
3. **Pi-hole**: set `PIHOLE_WEB_PASSWORD` in `.env`, and pre-pull the image if you like. Start it when no long downloads or uploads are running, since freeing port 53 briefly changes the server's own DNS:
   ```bash
   cd services/pihole && docker compose pull   # TZ/password warnings here are expected without --env-file
   ```
   Leave `RCLONE_REMOTE` in `.env` blank until the encrypted remote exists (section 9).
   To start: free port 53 first (start with `docker compose --env-file ../../.env up -d` so the password variable is filled in):
   ```bash
   sudo mkdir -p /etc/systemd/resolved.conf.d
   printf '[Resolve]\nDNSStubListener=no\n' | sudo tee /etc/systemd/resolved.conf.d/pihole.conf
   sudo ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf
   sudo systemctl restart systemd-resolved
   cd services/pihole && docker compose --env-file ../../.env up -d
   ```
   Then point the router's DNS at the server. If the Xfinity gateway won't allow a custom DNS server, set minimac as the tailnet's DNS server in the Tailscale admin console instead (covers every device on Tailscale, at home or away). On the server itself, run `sudo tailscale set --accept-dns=false` so it doesn't loop its own lookups back through Tailscale.
4. **WebODM** ✅: see `services/webodm/README.md`
5. **Cockpit** ✅ (web dashboard: graphs, logs, services, terminal):
   ```bash
   sudo apt install -y --no-install-recommends cockpit cockpit-pcp
   ```
   Open `https://minimac:9090` and accept the self-signed certificate warning. `--no-install-recommends` keeps apt from pulling in NetworkManager, which could take over the Ethernet config. Optional: stop the idle logout with
   `echo -e "[Session]\nIdleTimeout=0" | sudo tee /etc/cockpit/cockpit.conf`
6. **Admin tools** (optional):
   ```bash
   sudo apt install -y --no-install-recommends htop ncdu lm-sensors smartmontools
   ```
   `--no-install-recommends` matters here too: otherwise smartmontools pulls in a mail server with an interactive setup screen.

## 8. Backups
```bash
chmod +x scripts/backup.sh
crontab -e   # add: 0 3 * * * /home/USERNAME/geospatial-homelab/scripts/backup.sh
```
Test a restore once.

## 9. Off-site backup: Google Drive (encrypted)
Uses the personal Google account (student storage offer). Everything is encrypted client-side, so Google only stores ciphertext. Check when the student offer ends; if the quota drops, move to a paid plan or Backblaze B2.

### Own Google OAuth client (required: rclone's shared client ID is being retired)
In Google Cloud console (personal account): new project → enable **Google Drive API** → Google Auth Platform: app name, support email, audience **External**, contact email → Branding: home page + privacy policy URL (GitHub profile works) and authorized domain → Audience: **Publish app** (otherwise tokens expire every 7 days) → Clients: **Desktop app**. Save the client ID + secret in a password manager.

### Install and connect
```bash
sudo -v ; curl https://rclone.org/install.sh | sudo bash   # newer than Ubuntu's package
```
From the **laptop**, open a session with a tunnel so the laptop's browser can finish the login:
```bash
ssh -L 53682:localhost:53682 minimac
rclone config
```
1. **New remote** `gdrive` → type `drive` → paste your client ID and secret → scope `1` → auto config **y** → open the `127.0.0.1:53682` link in Safari/Chrome on the laptop → "Google hasn't verified this app" → Advanced → Go to rclone → Continue. Shared Drive: **n**.
   Test: `rclone lsd gdrive:`
2. **New remote** `gdrive-crypt` → type `crypt` → remote `gdrive:homelab-backup` → encrypt filenames: standard → set a strong password **and** salt.
3. **Save both passwords in a password manager.** Without them the backup is unrecoverable.
4. Set `RCLONE_REMOTE=gdrive-crypt:` in `.env`, then test:
```bash
rclone lsd gdrive-crypt:
./scripts/backup.sh
```
5. Test a restore once: `rclone copy gdrive-crypt:postgis /tmp/restore-test`

Also back up `~/.config/rclone/rclone.conf` somewhere safe (it holds the encryption keys, obscured).
