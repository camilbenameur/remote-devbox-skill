# Threat model

This document describes what the devbox scripts protect, what they do not, and which settings
reduce the remaining risk. It describes only what the scripts in this repository show. It is not an
audit of a running host: nothing here was measured on a live server, and anything the scripts leave
to the user, to the provider or to Tailscale's own settings is listed as such.

Every file reference below has the form `path:line` followed by a quoted fragment of that line. The
test `tests/test_hardening_claims.py` fails if a reference does not resolve or if the quoted text is
not on the referenced line(s), so the references cannot silently go stale when a script changes.

## Assets

| Asset | Where it lives | What an attacker gets |
| --- | --- | --- |
| SSH private key | `~/.ssh/devbox_ed25519` on the user's computer, empty passphrase (`client/unix/setup-devbox.sh:110`: `-N ''`) | A shell as the dev user, which has passwordless sudo by default (root) |
| Claude subscription session tokens | The CLI's login on the host (`~/.claude/.credentials.json`, whose presence the setup checks (`host/20-user-setup.sh:159`: `.credentials.json`)) and the desktop app's own session | Use of the account's subscription, and the ability to start sessions |
| Signed-in shared Chrome profile | `~/.config/devbox-chrome` on the host (`host/bin/devbox-chrome:16`: `$HOME/.config/devbox-chrome`) | Cookies and sessions of every account the user signed in to there; control of the browser through the debugging port while it is open |
| Exported YouTube/Google cookies (optional) | `~/.config/devbox/youtube-cookies.txt`, mode 600 (`host/bin/yt-cookies:27`: `chmod 600 "$OUT"`) | Google and YouTube sessions |
| VNC password | `~/.config/devbox/vnc-password`, mode 600 (`host/20-user-setup.sh:123`: `chmod 600 "$HOME/.config/devbox/vnc-password"`) | Sight of, and input into, the virtual screen where the signed-in Chrome runs |
| SMB share (optional) | The dev user's whole home folder, exported by `host/40-file-share.sh` (`host/40-file-share.sh:60`: `[homes]`) | Read and write of everything in the home folder, including the files above and `~/.ssh/authorized_keys` |
| Repositories and `gh` login | `~/dev`, `~/worktrees`, the `gh` credential helper (`host/20-user-setup.sh:86`: `gh auth setup-git`) | Source code, and push rights wherever the `gh` login has them |

## Trust boundaries

1. **The user's computer.** Holds the SSH private key and runs the desktop app. It is trusted
   entirely: the scripts do nothing to protect the host from it.
2. **The VPS.** One Linux account (the dev user) runs the agents, Chrome, the relay and the
   services. There is no separation between them: an agent has the same rights as the user.
3. **The tailnet.** Once public SSH is closed, the host is reachable only through Tailscale. The
   firewall lets everything arriving on `tailscale0` in (`host/30-root-lockdown.sh:47`: `ufw allow in on tailscale0`), so every
   device of the tailnet can reach every port of the host. Per-port rules or Tailscale ACLs are not
   set by these scripts.
4. **The shared Chrome and the pages it reads.** Agents read arbitrary web pages with a browser that
   holds the user's logins. A page is untrusted input given to a process that has authority.
   Playwright's other server (`playwright`) is separate: headless and isolated, no accounts
   (`host/20-user-setup.sh:94`: `PW_ARGS=(--headless --isolated)`).
5. **The vendors' services.** The Claude service (subscription login, Remote Control from
   claude.ai/code), Tailscale (coordination of the tailnet), GitHub, and the sources of the installed
   software (Ubuntu, NodeSource, Google, the Claude installer, Astral, Tailscale). The scripts trust
   them as described under "Supply chain" below.

## Threats, mitigations, residual risks

### 1. Prompt injection through pages read by the shared Chrome

A page can contain text that tries to steer an agent that reads it, while the browser is signed in
to the user's accounts.

Mitigations present:
- The `chrome` MCP server is only registered for the shared Chrome, and `playwright` (headless,
  isolated, no accounts) is registered next to it for anything that does not need a login
  (`host/20-user-setup.sh:143`: `claude mcp add chrome --scope user`).
- The server's `CLAUDE.md` header tells agents to show what they are about to do and wait for approval
  before any send, post, application or message, and never to type a password
  (`templates/host-header.md:13`: `show what you are about to do and wait for the user's`).
- Login mode starts Chrome with no debugging port, so a login is typed by a human on the screen and
  no agent can drive the browser meanwhile (`host/bin/devbox-browser:33`: `Chrome restarted in login mode`).

Residual risk:
- The header is an instruction to the model, not a technical control. Nothing in the scripts blocks
  a request, restricts the domains the `chrome` server may visit, or removes cookies.
- The Remote Control service and the relay start sessions with `--permission-mode auto`
  (`host/systemd/devbox-rc.service:10`: `--permission-mode auto`) (`host/bin/devbox-relay:434`: `"--permission-mode", "auto"`).
  A successful injection therefore runs with whatever that mode allows, as the dev user.

Recommended: sign in only to accounts the agents need, use `playwright` for public pages, and do
`devbox-browser login` / `normal` only when you are present. Prefer accounts with limited scopes.

### 2. Stolen SSH key

Mitigations present:
- sshd accepts keys only: (`host/10-root-bootstrap.sh:44`: `PasswordAuthentication no`) and (`host/10-root-bootstrap.sh:45`: `KbdInteractiveAuthentication no`).
- `AllowUsers` limits logins to the dev user (`host/10-root-bootstrap.sh:47`: `AllowUsers $allow`), and `--lock-ssh` leaves only that user with
  root login off (`host/10-root-bootstrap.sh:82`: `write_sshd "$DEV_USER" no`). Before the lock, the initial user also keeps access, with
  `prohibit-password` for root (`host/10-root-bootstrap.sh:191`: `write_sshd "$DEV_USER root" prohibit-password`).
- Forwarding is limited to local forwards, no X11 (`host/10-root-bootstrap.sh:54`: `AllowTcpForwarding local`) (`host/10-root-bootstrap.sh:55`: `X11Forwarding no`).
- fail2ban watches sshd (`host/10-root-bootstrap.sh:298`: `maxretry = 5`). It does not help against a valid stolen key.
- The client pins the host key and uses only that identity (`client/unix/setup-devbox.sh:192`: `IdentitiesOnly yes`) (`client/unix/setup-devbox.sh:138`: `StrictHostKeyChecking=yes`).
- `authorized_keys` is mode 600 in a mode 700 folder (`host/10-root-bootstrap.sh:179`: `chmod 600 "$AUTH_KEYS"`).
- After `host/30-root-lockdown.sh`, public port 22 is closed and the key is useless to anyone outside
  the tailnet (`host/30-root-lockdown.sh:49`: `ufw --force delete allow OpenSSH`).

Residual risk:
- The key has no passphrase, on purpose, so the desktop app can connect unattended
  (`client/unix/setup-devbox.sh:5`: `empty passphrase`). Anyone who copies the file can log in from the tailnet.
- The key carries no `from=` or `command=` restriction. The lockdown is a manual step
  (`host/30-root-lockdown.sh`, run by the user): until it is run, port 22 is open to the internet
  (`host/10-root-bootstrap.sh:288`: `ufw allow OpenSSH`).
- Tailscale key expiry and device approval are set in Tailscale's admin console, not by the scripts.

Recommended: keep the key only on your computer with full-disk encryption; run the lockdown; disable
Tailscale key expiry only for the host as the script says, and remove the key from the host's
`authorized_keys` and re-generate it if the computer is lost.

### 3. Passwordless sudo

By default the dev user gets `NOPASSWD:ALL` (`host/10-root-bootstrap.sh:143`: `NOPASSWD:ALL`).

Mitigations present:
- `SUDO_NOPASSWD=0` removes the sudoers file (`host/10-root-bootstrap.sh:148`: `rm -f "$SUDOERS_FILE"`) (set a password first; the script warns when none is set).
- The server's `CLAUDE.md` header asks agents to ask the user before any system change
  (`templates/host-header.md:60`: `ask the user before any system change`). That is an instruction, not a control.

Residual risk: any code running as the dev user is root: an injected agent, a stolen SSH key, a write
through the SMB share into `authorized_keys`. With the default, the other mitigations in this
document stop at the dev user's boundary.

Recommended: `SUDO_NOPASSWD=0` if you can accept typing a password for installs.

### 4. Leaked VNC password

Mitigations present:
- The VNC server listens on localhost only and requires the password
  (`host/systemd/devbox-vnc.service:5`: `-localhost`) (`host/systemd/devbox-vnc.service:5`: `-SecurityTypes VncAuth`).
- noVNC listens on the host's Tailscale address, never on the public address
  (`host/bin/devbox-novnc:18`: `listen="${ip:-127.0.0.1}"`); it falls back to `127.0.0.1` only when Tailscale gives no address.
- The password is random, generated once (`host/20-user-setup.sh:121`: `tr -dc 'A-Za-z0-9' | head -c 8`) and stored mode 600.
  It is printed on demand by `devbox-browser password` (`host/bin/devbox-browser:63`: `cat "$HOME/.config/devbox/vnc-password"`).

Residual risk:
- VNC authentication uses at most 8 characters (`host/20-user-setup.sh:120`: `VNC only uses the first 8 characters`): about 47 bits of entropy
  for an 8-character alphanumeric password. The scripts add no rate limiting for noVNC (fail2ban is
  configured for sshd only).
- The screen is shared (`-AlwaysShared`) and noVNC serves plain HTTP; on the tailnet the transport is
  encrypted by Tailscale, over an SSH tunnel by SSH, but there is no TLS of its own.
- Whoever sees the screen controls the signed-in Chrome, with the same effect as owning its cookies.

Recommended: reach the screen only from your own tailnet devices; keep Tailscale ACLs so that only
those devices can reach port 6080; rotate the password by deleting `~/.config/tigervnc/passwd` and
re-running `host/20-user-setup.sh` (it regenerates a password only when the file is missing).

### 5. An API key on the server

The setup is meant to run on the subscription. An `ANTHROPIC_API_KEY` in the environment would move
usage to API billing, and is a secret that sessions can read.

Mitigations present:
- `host/20-user-setup.sh` warns when `ANTHROPIC_API_KEY` appears in `~/.bashrc`, `~/.profile`,
  `~/.bash_profile` or `/etc/environment` (`host/20-user-setup.sh:41`: `grep -qs 'ANTHROPIC_API_KEY'`).
- `claude-task` starts sessions with the key and the auth token variables removed
  (`host/bin/claude-task:67`: `env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN`).
- `devbox-relay` strips every `ANTHROPIC_*` and `CLAUDE_CODE_*` variable from the environment of the
  copy it starts (`host/bin/devbox-relay:439`: `k.startswith(("ANTHROPIC_", "CLAUDE_CODE_"`).

Residual risk: the setup-time check is a warning, not a block, and looks only at those four files.
A key exported anywhere else (a systemd unit, another dotfile, a tmux session) is not detected, and
the Remote Control service does not strip it. Nothing scans the environment afterwards.

Recommended: never export the key on the host; run `grep -c ANTHROPIC_API_KEY ~/.bashrc ~/.profile`
after installs, as SKILL.md suggests.

### 6. noVNC or the CDP port exposed

Mitigations present:
- Chrome's debugging port is requested only in `--cdp` mode (`host/bin/devbox-chrome:44`: `--cdp)   ARGS+=(--remote-debugging-port=9222)`) and the script
  expects it on `127.0.0.1` only. It passes no `--remote-debugging-address`, so this relies on Chrome's
  default of loopback; the MCP server reaches it at `127.0.0.1:9222` (`host/20-user-setup.sh:143`: `--cdp-endpoint http://127.0.0.1:9222`).
- `devbox-browser` itself only talks to `127.0.0.1:9222` (`host/bin/devbox-browser:41`: `curl -fs http://127.0.0.1:9222/json/version`).
- The default firewall policy drops incoming traffic (`host/10-root-bootstrap.sh:285`: `ufw default deny incoming`) and after the lockdown only
  `tailscale0` is allowed in. Port 6080 and 9222 are therefore not open to the internet by the
  scripts.

Residual risk:
- The debugging protocol has no authentication: any process of the dev user, any agent, and any
  local forwarding can drive Chrome with all its cookies. Do not forward port 9222 (for example with
  `ssh -R`, which sshd refuses here, or `-L` to another machine).
- Before the lockdown runs, the firewall's allow rules are `OpenSSH` and 41641/udp only
  (`host/10-root-bootstrap.sh:290`: `ufw allow 41641/udp`); 6080 is still not reachable publicly, but only because ufw is on. The scripts do
  not check that ufw stayed enabled.
- Every tailnet device can reach 6080 (see "Trust boundaries").

### 7. SMB share abuse

Mitigations present (all in `host/40-file-share.sh`, optional):
- SMB3 only, signing mandatory, encryption required (`host/40-file-share.sh:41`: `server min protocol = SMB3`) (`host/40-file-share.sh:42`: `server signing = mandatory`) (`host/40-file-share.sh:43`: `smb encrypt = required`).
- No guest, no anonymous access, no NetBIOS, no printing (`host/40-file-share.sh:39`: `map to guest = never`) (`host/40-file-share.sh:40`: `restrict anonymous = 2`) (`host/40-file-share.sh:44`: `disable netbios = yes`).
- Only tailnet addresses and localhost are accepted (`host/40-file-share.sh:50`: `hosts allow = 100.64.0.0/10 127.0.0.1`) and everything else is denied
  (`host/40-file-share.sh:51`: `hosts deny = 0.0.0.0/0`).
- Only the owner can use their home share (`host/40-file-share.sh:64`: `valid users = %S`). It is not browseable (`host/40-file-share.sh:62`: `browseable = no`).
- The script tells the user when ufw is not active (`host/40-file-share.sh:78`: `ufw is not active`).
- The share password is separate (`smbpasswd`), chosen by the user.

Residual risk:
- The share exports the entire home, writable (`host/40-file-share.sh:63`: `read only = no`): an SMB login can read the VNC password, the Chrome
  profile, the Claude login, and `~/.ssh/authorized_keys`, and can write to the last, which gives a
  shell as the dev user. The SMB password therefore carries the same weight as the SSH key.
- `hosts allow` covers the whole 100.64.0.0/10 range, so every tailnet device may try to log in.
- The share's password strength is the user's choice; the scripts set no lockout.

Recommended: set `read only = yes` or export only `~/dev` if you need no write access; use a long
SMB password; leave the share off (it is optional) if you do not use it.

### 8. The relay resuming a session that should stay stopped

`devbox-relay` resumes a cut-off Desktop session in the background, as a copy, while the user's
computer is off.

Mitigations present:
- It acts only when Desktop has been absent for `RELAY_ABSENCE_MIN` (default 10) minutes
  (`host/bin/devbox-relay:50`: `ABSENCE_MIN = float(`) and only if `claude agents` answers (`host/bin/devbox-relay:488`: `if live is None:`).
- It considers only sessions created by Desktop (`host/bin/devbox-relay:505`: `!= "claude-desktop"`), never a relayed copy
  (`host/bin/devbox-relay:504`: `a relayed copy is never relayed in turn`), and nothing idle for more than 24 h
  (`host/bin/devbox-relay:56`: `MAX_AGE_H = 24`).
- A session the user stopped with Escape counts as finished (`host/bin/devbox-relay:312`: `a deliberate stop`), and a session that was not
  alive when Desktop left is left alone (`host/bin/devbox-relay:331`: `an earlier stop (closed`).
- Each session is relayed once and retried at most `MAX_ATTEMPTS` (3) times after failure
  (`host/bin/devbox-relay:58`: `MAX_ATTEMPTS = 3`); a session already handled is skipped unless the conversation moved on
  (`host/bin/devbox-relay:364`: `def already_handled`).
- The prompt given to the copy tells it to stop and ask before sending, publishing, spending or
  deleting (`host/bin/devbox-relay:72`: `do not act: `). That is again an instruction to the model.
- A SessionStart hook warns the original session that it was relayed, so the work is not done twice
  (`host/bin/devbox-relay:592`: `do not modify anything, not even to check`).
- `RELAY_DRY_RUN=1` logs without relaying (`host/bin/devbox-relay:53`: `DRY = os.environ.get("RELAY_DRY_RUN")`).

Residual risk:
- There is no on-disk "never relay this session" marker. The way to keep a session stopped is to stop
  it with Escape before leaving, or to stop the service: `systemctl --user stop devbox-relay`
  (`disable --now` to keep it off after a reboot).
- A session whose last state is "waiting" for a permission or a question is relayed after
  `RELAY_WAIT_MIN` minutes of silence, and the copy runs in `auto` permission mode, so it may decide
  that permission itself.
- The relay can SIGTERM the original process when it relays for `auth` or `waiting`
  (`host/bin/devbox-relay:459`: `os.kill(int(pid), signal.SIGTERM)`).

Recommended: finish or explicitly stop sessions that must not continue before closing the desktop
app; keep `devbox-relay` disabled if you do not want any automatic continuation.

## Supply chain

- Several installers are piped to a shell with no checksum: Node's setup script
  (`host/10-root-bootstrap.sh:242`: `-o /tmp/nodesource_setup.sh`) is downloaded then run as root, Tailscale's the same way, and `uv`
  (`host/20-user-setup.sh:54`: `astral.sh/uv/install.sh`) and the Claude installer (`host/20-user-setup.sh:60`: `claude.ai/install.sh`) run as the dev user.
  Only the optional `gatehaul` binary is checked against `SHA256SUMS` (`host/20-user-setup.sh:73`: `sha256sum -c`).
- The Playwright MCP package is pinned (`host/20-user-setup.sh:17`: `PW_MCP_VERSION="${PW_MCP_VERSION:-0.0.84}"`). The `-y` flag of `npx` installs it without asking.
- `unattended-upgrades` is enabled for security updates (`host/10-root-bootstrap.sh:307`: `Unattended-Upgrade "1"`).

## Summary of recommended settings

| Setting | Effect | Where |
| --- | --- | --- |
| Run `host/30-root-lockdown.sh` | Public port 22 closed, tailnet only | (`host/30-root-lockdown.sh:49`: `ufw --force delete allow OpenSSH`) |
| `SUDO_NOPASSWD=0` | Agents and a stolen key no longer get root directly | (`host/10-root-bootstrap.sh:94`: `case "$SUDO_NOPASSWD" in`) |
| Tailscale ACLs | Limit which tailnet devices reach 22, 445, 6080 | Outside these scripts |
| Disable Tailscale key expiry for the host | The host does not drop out of the tailnet | Tailscale admin console |
| Do not install the SMB share, or make it read only / `~/dev` only | Removes the write path to `authorized_keys` | `host/40-file-share.sh` |
| Passphrase on the SSH key | Not possible with the desktop app's unattended connection | Trade-off, see above |
| Keep `devbox-browser normal` for working sessions only | The debugging port is closed during logins | (`host/bin/devbox-browser:33`: `Chrome restarted in login mode`) |
| Never export `ANTHROPIC_API_KEY` on the host | Subscription billing, no key to steal | (`host/20-user-setup.sh:41`: `grep -qs 'ANTHROPIC_API_KEY'`) |

## Out of scope

This model does not cover compromise of the provider's hypervisor or console, of Tailscale's
coordination service, or of the Claude service itself; nor vulnerabilities in Chrome, sshd, Samba
or TigerVNC beyond what their configuration shown here prevents.
