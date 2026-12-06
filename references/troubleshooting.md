# Troubleshooting

Problems met while building and using the reference setup, with their fix.

Contents: SSH and network, Server, Browser and screen, File share, Sessions, Memory, Sites that block
the server, Oracle Cloud, Backup.

## SSH and network

| Symptom | Cause and fix |
|---|---|
| `ssh-keyscan` on Windows fails with "unsupported KEX sntrup761" | Windows OpenSSH 9.5 does not support that key exchange in `ssh-keyscan`. The setup script asks `ssh -o StrictHostKeyChecking=ask` instead. |
| The desktop app refuses the SSH environment | Windows OpenSSH older than 9.4: `winget install Microsoft.OpenSSH.Preview`. The key must have no passphrase. |
| `scp` from Git Bash hangs on Windows | Use `C:\Windows\System32\OpenSSH\scp.exe`. |
| Locked out after `30-root-lockdown.sh` | Provider console, sign in, then `sudo ufw allow OpenSSH` (ufw hosts) or re-add `-A INPUT -p tcp --dport 22 -j ACCEPT` before the REJECT line of `/etc/iptables/rules.v4` and `sudo netfilter-persistent reload` (Oracle hosts). |
| The devbox left the tailnet after months | Key expiry: Tailscale admin console, Machines, Disable key expiry; then `sudo tailscale up` from the provider console. |
| `ssh -N -L <port>:localhost:<port>` fails with a bind or permission error on Windows | Windows reserves whole port ranges (Hyper-V, WSL). `netsh interface ipv4 show excludedportrange protocol=tcp` lists them: pick a local port outside. Use `127.0.0.1`, not `::1` (Node can be refused on the IPv6 loopback). |
| "channel open failed" or "session request failed" with many sessions | `MaxSessions` in sshd is too low. The bootstrap sets 20 in `/etc/ssh/sshd_config.d/01-devbox.conf`: raise it there, then `sudo systemctl reload ssh`. |
| Sessions no longer start after a month away | The desktop app's engine on the devbox stops after 30 days without a connection. Connect the app once: it starts the engine again. |

## Server

| Symptom | Cause and fix |
|---|---|
| `apt` waits on a lock right after the first boot | cloud-init is still running. The bootstrap waits for `cloud-init status --wait` and uses a 600 s lock timeout. A cloud-init error at boot on some providers is harmless. |
| `modprobe zram` fails | Some provider kernels have no zram (Contabo). Swap only; the script skips zram. |
| `devbox-rc` keeps restarting | Another `claude remote-control` already serves `~/dev` (for example one started by hand in tmux). Stop it, then `systemctl --user restart devbox-rc`. |
| `devbox-rc` never starts | The one-time confirmations were not given: run `cd ~/dev && claude remote-control` by hand once, answer `y` twice, then create `~/.config/devbox/rc-accepted`. |
| claude.ai says "Sign in again to verify your device" | Remote Control's trusted devices check. The user signs in again on claude.ai. |

## Browser and screen

| Symptom | Cause and fix |
|---|---|
| Chrome ignores `--remote-debugging-port` | Chrome 136 and later need a non-default `--user-data-dir`. `devbox-chrome` uses `~/.config/devbox-chrome`. |
| Google refuses to sign in ("This browser may not be secure") | Sign in in login mode (`devbox-browser login`), which has no debugging port, then `devbox-browser normal`. |
| A Chrome opened from the screen has no accounts | It used the default profile. Use the task bar icon, the right-click menu or `devbox-browser open [url]`. |
| noVNC asks for a password | The VNC password: `devbox-browser password`. |
| The screen opens without a password | The unit file was changed but the running VNC server was not restarted, so it still runs with `-SecurityTypes None`. Check the live process: `ps -o args -C Xtigervnc` must show `VncAuth`, and `devbox-browser status` must say `VNC password: on`. Then `systemctl --user daemon-reload && systemctl --user restart devbox-vnc devbox-novnc`. Restarting cuts the shared Chrome: tell the user first. |
| noVNC unreachable | It listens on the Tailscale address only. Without Tailscale: `ssh -N -L 6080:localhost:6080 devbox`. |
| YouTube: "Sign in to confirm you're not a bot" | Datacenter IPs are blocked. `yt-cookies` exports the YouTube cookies of the logged-in Chrome to `~/.config/devbox/youtube-cookies.txt`; pass `--cookies` to yt-dlp, and install Deno (recent yt-dlp needs a JavaScript runtime for YouTube). |

## File share

| Symptom | Cause and fix |
|---|---|
| Windows asks for credentials again and again | Windows first tries the Windows account. Give the user name as `devbox\<user>` (or `<tailscale-ip>\<user>`) and the password set with `smbpasswd -a`. |
| "The network path was not found" | Tailscale is off on the computer, or the name does not resolve: use `\\<tailscale-ip>\<user>`. Check `Test-NetConnection devbox -Port 445`. |
| Access denied right after setup | No SMB account yet: `sudo smbpasswd -a <user>` on the devbox. SMB passwords are separate from Linux ones. |

## Sessions

| Symptom | Cause and fix |
|---|---|
| A `claude-task` session exits right away | The folder trust question defaults to "No, exit". `claude-task` moves to "Yes, I trust this folder" before pressing Enter; check `claude-task show <name>`. |
| A `claude-task` session with a long instruction never starts | Older versions typed the instruction into tmux, and a line over 4,095 bytes was cut by the tty, leaving the quote open. Fixed: the instruction now goes through `~/.local/state/claude-task/<name>.prompt`. Update `claude-task` from `host/bin`. For unattended launches, add the start check of [daily-use.md](daily-use.md). |
| Plugin hooks do not fire in SSH sessions | The app does not send them. Declare them in the devbox's `~/.claude/settings.json` (SKILL.md, Phase 6). |
| Usage is billed to the API | `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` is set on the devbox. Remove it; check with `/status` in a session. |
| A relayed original session starts redoing the work | The guard hook is missing: `jq .hooks.SessionStart ~/.claude/settings.json` must contain `devbox-relay guard`. Re-run `20-user-setup.sh`. |
| The relay did nothing | `devbox-relay status` shows what it sees. A session that finished its turn, was interrupted, or was idle long before the app left is not relayed, by design. |
| A relay session shows "Remote Control disconnected" and `claude agents --json` lists it without a `pid` | The daemon retired it after ~8 h idle (`grep retire ~/.claude/daemon.log`). Bring it back with `claude respawn <id>`; pin it by adding its short id to the JSON list in `~/.claude/jobs/pins.json`. Relays made by `devbox-relay` are pinned automatically. |
| A message to another session fails with "PreToolUse hook did not respond before its timeout (host client may be unreachable)" | The `to` was a `local_<id>`: that path goes through the desktop app on the computer, which is asleep or off the network. Send by the `ListAgents` name, or by the address `peer-sock <id>` prints. The server's `CLAUDE.md` header says so; if sessions keep using ids, re-run the sync of Phase 6. See [how-it-works.md](how-it-works.md), "Messages between sessions". |
| A message to another session is "held", then expires undelivered | The two sessions run in different permission modes and the receiver cannot ask for approval. `jq .crossSessionInbound ~/.claude/settings.json` must say `"accept"` (set by `20-user-setup.sh`); sessions started before the change keep the old value until they restart. |
| `devbox-relay test` fails | Claude Code's output format may have changed: read the failing case and the transcript format in `~/.claude/projects/*/*.jsonl`. |

## Memory

| Symptom | Cause and fix |
|---|---|
| `devbox-chrome` restarts by itself, "browser closed" errors, tabs vanish | The kernel killed Chrome for lack of memory. Count the kills: `journalctl --user \| grep -c oom-kill` (and `journalctl -k \| grep -ci "out of memory"` with sudo). On the reference devbox: 19 kills in 4 weeks, 7 of them Chrome. systemd restarts it, but every tab is lost: agents list the tabs again. |
| Everything is slow, load above the core count | `free -h; uptime`. Who holds the memory: `ps -eo rss,etime,args --sort=-rss \| head -15`; sessions: `claude agents`, `claude-task list`. |

Cures, from the most effective: archive idle desktop conversations (22 archived once freed 6 GB);
stop finished `claude-task` sessions; kill stale preview servers; restart the shared Chrome when
nobody is mid-task (`systemctl --user restart devbox-chrome`); move heavy compute to another machine
([daily-use.md](daily-use.md)). Prefer 16 to 24 GB at order time.

Optional, a system change to **ask about first**: `earlyoom` kills the biggest offender early
instead of letting the kernel pick, and `OOMScoreAdjust=` on `devbox-chrome` makes Chrome the first
victim instead of a session. These are not installed by the setup scripts.

## Sites that block the server

| Symptom | Cause and fix |
|---|---|
| HTTP 403, an anti-bot page, a captcha, or a ban after a few pages | The site refuses datacenter IP ranges. Ranked remedies in [daily-use.md](daily-use.md), section 6: the VNC hand-over, signing in with email instead of Google, a temporary Tailscale exit node through the user's computer, or stop. Never evade the check. |
| Google says "This browser may not be secure" | Chrome is driven through a debugging port. `devbox-browser login`, sign in on the screen, then `devbox-browser normal`. |

## Oracle Cloud

| Symptom | Cause and fix |
|---|---|
| The instance has no public IPv4 and SSH cannot connect | The create form left the public address off. Instance page > Networking > "Connect public subnet to internet", then edit the VNIC's IP: Ephemeral public IP. See [order-oracle.md](order-oracle.md), section 5. |
| `cloud-init status: error` on first boot, `apt` "Network is unreachable" | The VM had no internet on first boot because of the missing public IP. Fix the IP, then the bootstrap installs its own packages over SSH. |
| ufw removed `iptables-persistent`, the host firewall is gone after a reboot | On Oracle's Ubuntu image, installing ufw removes `iptables-persistent` and `netfilter-persistent`. The scripts now detect `/etc/iptables/rules.v4` and use iptables without ufw. If you installed ufw by hand: reinstall both packages, `systemctl enable netfilter-persistent`, `netfilter-persistent reload`, restart fail2ban. Do not touch the `InstanceServices` OUTPUT rules for 169.254.0.0/16. |
| `rpcbind` listens on port 111 | Enabled on Oracle's image. `sudo systemctl disable --now rpcbind.service rpcbind.socket` and `mask` both. |
| "Out of host capacity" at creation | Try another availability domain, 1 OCPU / 6 GB first, or retry later: [order-oracle.md](order-oracle.md), section 4. |
| Oracle mails that the instance is idle | Idle reclamation: 7 days with CPU 95th percentile, network and memory all under 20 %. Run real work on it, or accept the risk. |
| The console shows the sign-in page again | The session expired. If the agent drives the devbox's shared Chrome: the user runs `devbox-browser login`, signs in on the screen, then `devbox-browser normal`. Signing in on the computer's own browser does not help. |
| Locked out after the lockdown, serial console asks for a password | Oracle images have no password. Set one before the lockdown (`sudo passwd <user>`) if you want the serial console as a rescue path. |

## Backup

| Symptom | Cause and fix |
|---|---|
| The first upload to Google Drive crawls, then `Fatal: unable to save snapshot` with `rateLimitExceeded` in the journal | rclone's built-in Google client is shared by all rclone users and is often throttled. Use a dedicated OAuth client (references/backup.md, section 2). A new client does not see the files of the old one: start a fresh repository. |
| The backup works for a week, then fails with `invalid_grant` | The Google app is still in Testing: refresh tokens die after 7 days. Google Auth Platform, Audience, Publish app (In production), then sign in again. |
| `Publish app` is greyed out | Google wants a home page and a privacy policy link on an authorized domain (Branding). |
| `rclone purge` on the old folder: `appNotAuthorizedToChild` | With `drive.file`, delete the files first (`rclone delete <remote>:<folder>`), then `rclone rmdirs <remote>:<folder>`. |
| `50-backup.sh` says "Repository unreadable" on a rebuilt host | restic's message is shown above it: wrong password, or a sign-in that does not see the repository (with `drive.file`, only the same OAuth client sees it). Never answer with `INIT=1`: that would start an empty repository next to the real one. |
| `devbox-gdrive-auth finish` exits with code 3 | The user has not approved the consent link yet: run it again. If the link expired, run `start` again. |
| `restore` fails: "exclude and include patterns are mutually exclusive" | restic 0.16 limitation: restore with several `--include` only. |
| The journal lists Chrome databases as skipped | Expected: Chrome keeps `Login Data`, `Web Data` and `History` under an exclusive lock; restic still copies the raw files. Only `Cookies` gets a consistent copy. |
| `systemctl is-active devbox-backup` says `activating` | A oneshot service is "activating" for the whole run. `sudo devbox-backup status` or `journalctl -fu devbox-backup`. |
