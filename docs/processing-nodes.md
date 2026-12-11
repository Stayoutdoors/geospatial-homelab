# Processing nodes: a second machine for WebODM

The Mac mini runs WebODM, but its 2012 dual-core CPU is slow for large flights. A Windows laptop (the **HP laptop**: Ryzen 5 5625U, 6 cores / 12 threads, 16 GB) now runs **NodeODX** and is added to WebODM as a processing node. A job sent to it runs roughly 3–4× faster than on the Mac mini, and the results come back to WebODM as usual.

```
 WebODM (Mac mini) ──LAN──▶ NodeODX :3000 (HP laptop, Docker Desktop / WSL2)
        └──────────────▶ node-odx-1 (Mac mini, built in)
```

## 1. Network

- Both machines are wired to the same gigabit hub. `iperf3` between them measured **926 Mbit/s**, so moving several GB of photos to the node takes about a minute.
- **`.local` names:** install avahi on the Mac mini so other machines can reach it as `minimac.local`:
  ```bash
  sudo apt install -y avahi-daemon
  ```
- Tailscale is also installed on the HP laptop for remote access.

## 2. Remote access: OpenSSH on Windows

The built-in "OpenSSH Server" optional feature failed to install, so use the winget package instead (PowerShell as Administrator):
```powershell
winget install Microsoft.OpenSSH.Preview
```
For an account that is an administrator, Windows ignores `~/.ssh/authorized_keys`. Put the public key in the shared file and lock down its permissions:
```powershell
Add-Content C:\ProgramData\ssh\administrators_authorized_keys "ssh-ed25519 AAAA… laptop"
icacls C:\ProgramData\ssh\administrators_authorized_keys /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F"
```
Make SSH sessions open in PowerShell instead of `cmd`, so commands behave the same as on the desktop:
```powershell
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell -Value "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" -PropertyType String -Force
```

## 3. Keep it awake and running

```powershell
powercfg /change standby-timeout-ac 0                                   # never sleep on AC power
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0        # closing the lid does nothing
powercfg /setactive SCHEME_CURRENT
```
**Auto-login** so Docker comes back after a reboot: Settings → Accounts → Sign-in options → turn off *"only allow Windows Hello sign-in"*, then run `netplwiz` and untick *"Users must enter a user name and password"*.

## 4. Docker Desktop (WSL2)

1. Install WSL2 (`wsl --install`) and Docker Desktop with the WSL2 backend. Set it to start at login; no Docker account sign-in is needed.
2. Give WSL most of the RAM, with swap as a safety net. Create `%UserProfile%\.wslconfig`:
   ```ini
   [wsl2]
   memory=13GB
   swap=16GB
   ```
   Then `wsl --shutdown` and restart Docker Desktop.

## 5. NodeODX

**Run the first `docker pull` on the laptop's own desktop, not over SSH** (see Lessons). After that, start it:
```powershell
docker run -d --name nodeodx --restart unless-stopped -p 3000:3000 webodm/nodeodx
New-NetFirewallRule -DisplayName "NodeODX" -Direction Inbound -Protocol TCP -LocalPort 3000 -Action Allow
```
- `--restart unless-stopped` brings the node back whenever Docker Desktop starts.

In WebODM: **Processing Nodes → Add New**, enter the laptop's address and port `3000`. Then, when creating a task, choose the node under **Processing Node**.

## Lessons

- **`docker pull` over SSH fails** with `error getting credentials … A specified logon session does not exist`. Docker Desktop's credential helper (`credsStore`) needs the desktop login session. Do the first pull on the laptop itself; `docker run` and other commands work fine over SSH afterwards.
- **cmd vs PowerShell over SSH:** Windows OpenSSH opens `cmd` by default, so PowerShell commands fail in confusing ways. Set `DefaultShell` (step 2).
- **Admin accounts use `administrators_authorized_keys`**, not the per-user file, and it must not be readable by other users.

## Next: ClusterODX

Run **ClusterODX** on the Mac mini to sit in front of both nodes and hand out jobs automatically. Note that split-merge doesn't merge textured 3D models, so for 3D jobs, send the whole task to the faster node instead of splitting it.
