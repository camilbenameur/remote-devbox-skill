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
| Claude subscription session tokens | The CLI's login on the host (`~/.claude/.credentials.json`, whose presence the setup checks (`host/20-user-setup.sh:174`: `.credentials.json`)) and the desktop app's own session | Use of the account's subscription, and the ability to start sessions |
| Signed-in shared Chrome profile | `~/.config/devbox-chrome` on the host (`host/bin/devbox-chrome:16`: `$HOME/.config/devbox-chrome`) | Cookies and sessions of every account the user signed in to there; control of the browser through the debugging port while it is open |
| Exported YouTube/Google cookies (optional) | `~/.config/devbox/youtube-cookies.txt`, mode 600 (`host/bin/yt-cookies:27`: `chmod 600 "$OUT"`) | Google and YouTube sessions |
| VNC password | `~/.config/devbox/vnc-password`, mode 600 (`host/20-user-setup.sh:132`: `chmod 600 "$HOME/.config/devbox/vnc-password"`) | Sight of, and input into, the virtual screen where the signed-in Chrome runs |
| SMB share (optional) | The dev user's whole home folder, exported by `host/40-file-share.sh` (`host/40-file-share.sh:66`: `[homes]`) | Read and write of everything in the home folder, including the files above and `~/.ssh/authorized_keys` |
| ntfy topic (optional) | `~/.config/devbox/ntfy-topic`, read by `host/bin/notif` (`host/bin/notif:39`: `ntfy-topic`) | Anyone who knows the topic name can read the notifications and send fake ones; messages cross the ntfy server in clear text, so they must hold no secret |
| Repositories and `gh` login | `~/dev`, `~/worktrees`, the `gh` credential helper (`host/20-user-setup.sh:87`: `gh auth setup-git`) | Source code, and push rights wherever the `gh` login has them |

## Trust boundaries

1. **The user's computer.** Holds the SSH private key and runs the desktop app. It is trusted
   entirely: the scripts do nothing to protect the host from it.
2. **The VPS.** One Linux account (the dev user) runs the agents, Chrome, the relay and the
   services. There is no separation between them: an agent has the same rights as the user.
3. **The tailnet.** Once public SSH is closed, the host is reachable only through Tailscale. The
   firewall lets everything arriving on `tailscale0` in (`host/30-root-lockdown.sh:66`: `ufw allow in on tailscale0`). On hosts that use
   an iptables rules file instead of ufw, such as Oracle Cloud Ubuntu images, the rule is `-i tailscale0 ... -j ACCEPT`
   (`host/lib/iptables-rules.sh:22`: `IPT_TAILNET_SPEC=`), so every
   device of the tailnet can reach every port of the host. Per-port rules or Tailscale ACLs are not
   set by these scripts.
4. **The shared Chrome and the pages it reads.** Agents read arbitrary web pages with a browser that
   holds the user's logins. A page is untrusted input given to a process that has authority.
   Playwright's other server (`playwright`) is separate: headless and isolated, no accounts
   (`host/20-user-setup.sh:95`: `PW_ARGS=(--headless --isolated)`).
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
  (`host/20-user-setup.sh:152`: `claude mcp add chrome --scope user`).
- The server's `CLAUDE.md` header tells agents to show what they are about to do and wait for approval
  before any send, post, application or message, and never to type a password
  (`templates/host-header.md:13`: `show what you are about to do and wait for the user's`).
- Login mode starts Chrome with no debugging port, so a login is typed by a human on the screen and
  no agent can drive the browser meanwhile (`host/bin/devbox-browser:49`: `Chrome restarted in login mode`).

Residual risk:
- The header is an instruction to the model, not a technical control. Nothing in the scripts blocks
  a request, restricts the domains the `chrome` server may visit, or removes cookies.
- The Remote Control service and the relay start sessions with `--permission-mode auto`
  (`host/systemd/devbox-rc.service:12`: `--permission-mode auto`) (`host/bin/devbox-relay:434`: `"--permission-mode", "auto"`).
  A successful injection therefore runs with whatever that mode allows, as the dev user.
- Sessions of the host deliver messages to each other without asking, even across permission modes
  (`host/20-user-setup.sh:168`: `.crossSessionInbound //= "accept"`). An injected session can
  therefore pass instructions to the others. They arrive marked as coming from another session, and
  the model is told to treat them as a teammate's request, not as the user's approval; that is an
  instruction to the model, not a control. Set `"crossSessionInbound": "hold"` in
  `~/.claude/settings.json` to have each message approved, at the cost of desktop and background
  sessions dropping messages they cannot ask about.

Recommended: sign in only to accounts the agents need, use `playwright` for public pages, and do
`devbox-browser login` / `normal` only when you are present. Prefer accounts with limited scopes.

### 2. Stolen SSH key

Mitigations present:
- sshd accepts keys only: (`host/10-root-bootstrap.sh:54`: `PasswordAuthentication no`) and (`host/10-root-bootstrap.sh:55`: `KbdInteractiveAuthentication no`).
- `AllowUsers` limits logins to the dev user (`host/10-root-bootstrap.sh:57`: `AllowUsers $allow`), and `--lock-ssh` leaves only that user with
  root login off (`host/10-root-bootstrap.sh:92`: `write_sshd "$DEV_USER" no`). Before the lock, the initial user also keeps access, with
  `prohibit-password` for root (`host/10-root-bootstrap.sh:221`: `write_sshd "$DEV_USER root" prohibit-password`).
- Forwarding is limited to local forwards, no X11 (`host/10-root-bootstrap.sh:64`: `AllowTcpForwarding local`) (`host/10-root-bootstrap.sh:65`: `X11Forwarding no`).
- fail2ban watches sshd (`host/10-root-bootstrap.sh:387`: `maxretry = 5`). It does not help against a valid stolen key.
- The client pins the host key and uses only that identity (`client/unix/setup-devbox.sh:192`: `IdentitiesOnly yes`) (`client/unix/setup-devbox.sh:138`: `StrictHostKeyChecking=yes`).
- `authorized_keys` is mode 600 in a mode 700 folder (`host/10-root-bootstrap.sh:209`: `chmod 600 "$AUTH_KEYS"`).
- After `host/30-root-lockdown.sh`, public port 22 is closed and the key is useless to anyone outside
  the tailnet (`host/30-root-lockdown.sh:68`: `ufw --force delete allow OpenSSH`). On an iptables host the script removes the
  public tcp 22 rule from the rules file (`host/30-root-lockdown.sh:85`: `drop_public_ssh "$new_rules"`) and then checks the running rules (`host/30-root-lockdown.sh:96`: `has_public_ssh_rule "$live"`).
- The lockdown proves the tailnet path first. On an iptables host it refuses to run when the tailnet
  ACCEPT rule is missing from the running rules or from the file (`host/30-root-lockdown.sh:82`: `No tailnet ACCEPT rule is active`),
  and it refuses while an SSH session does not come from the tailnet (`host/30-root-lockdown.sh:61`: `not from Tailscale`).
- On an iptables host the new file is checked before it replaces the old one (`host/10-root-bootstrap.sh:357`: `iptables-restore --test`),
  and the bootstrap refuses a file whose INPUT chain does not end closed (`host/10-root-bootstrap.sh:353`: `add_tailnet_rules "$new_rules"`).
  The running rules are changed one rule at a time, never reloaded from the file, so the chains of
  fail2ban and tailscaled stay (`host/lib/iptables-rules.sh:13`: `chains that fail2ban and tailscaled add at run time`).
  The chosen backend is recorded, so a later run cannot switch to ufw (`host/10-root-bootstrap.sh:380`: `echo "$FW" > "$DEVBOX_FW_FILE"`).

Residual risk:
- On an Oracle host the serial console cannot log in, because the images have no password. The
  lockdown prints a note; give the dev user a password (`sudo passwd <user>`) before it if you want that way back in.
  A mistake that closes SSH with no tailnet path then leaves no way in that these scripts can offer.
- The key has no passphrase, on purpose, so the desktop app can connect unattended
  (`client/unix/setup-devbox.sh:5`: `empty passphrase`). Anyone who copies the file can log in from the tailnet.
- The key carries no `from=` or `command=` restriction. The lockdown is a manual step
  (`host/30-root-lockdown.sh`, run by the user): until it is run, port 22 is open to the internet
  (`host/10-root-bootstrap.sh:331`: `ufw allow OpenSSH`).
- Tailscale key expiry and device approval are set in Tailscale's admin console, not by the scripts.

Recommended: keep the key only on your computer with full-disk encryption; run the lockdown; disable
Tailscale key expiry only for the host as the script says, and remove the key from the host's
`authorized_keys` and re-generate it if the computer is lost.

### 3. Passwordless sudo

By default the dev user gets `NOPASSWD:ALL` (`host/10-root-bootstrap.sh:173`: `NOPASSWD:ALL`).

Mitigations present:
- `SUDO_NOPASSWD=0` removes the sudoers file (`host/10-root-bootstrap.sh:178`: `rm -f "$SUDOERS_FILE"`) (set a password first; the script warns when none is set).
- The server's `CLAUDE.md` header asks agents to ask the user before any system change
  (`templates/host-header.md:81`: `ask the user before any system change`). That is an instruction, not a control.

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
- `devbox-browser status` reads the command line of the running Xtigervnc and reports whether it
  really runs with a password (`host/bin/devbox-browser:40`: `VNC password: OFF`).
- The password is random, generated once (`host/20-user-setup.sh:130`: `tr -dc 'A-Za-z0-9' | head -c 8`) and stored mode 600.
  It is printed on demand by `devbox-browser password` (`host/bin/devbox-browser:80`: `cat "$HOME/.config/devbox/vnc-password"`).

Residual risk:
- VNC authentication uses at most 8 characters (`host/20-user-setup.sh:129`: `VNC only uses the first 8 characters`): about 47 bits of entropy
  for an 8-character alphanumeric password. The scripts add no rate limiting for noVNC (fail2ban is
  configured for sshd only).
- The screen is shared (`-AlwaysShared`) and noVNC serves plain HTTP; on the tailnet the transport is
  encrypted by Tailscale, over an SSH tunnel by SSH, but there is no TLS of its own.
- Whoever sees the screen controls the signed-in Chrome, with the same effect as owning its cookies.
- A change to `devbox-vnc.service` is not applied to a server that is already running: a screen that
  was started by an older unit keeps its old options until `systemctl --user restart devbox-vnc`.
  The status line above shows it, but nothing checks it on its own: run `devbox-browser status`
  after an update.

Recommended: reach the screen only from your own tailnet devices; keep Tailscale ACLs so that only
those devices can reach port 6080; rotate the password by deleting `~/.config/tigervnc/passwd` and
re-running `host/20-user-setup.sh` (it regenerates a password only when the file is missing).

### 5. An API key on the server

The setup is meant to run on the subscription. An `ANTHROPIC_API_KEY` in the environment would move
usage to API billing, and is a secret that sessions can read.

Mitigations present:
- `host/20-user-setup.sh` warns when `ANTHROPIC_API_KEY` appears in `~/.bashrc`, `~/.profile`,
  `~/.bash_profile` or `/etc/environment` (`host/20-user-setup.sh:42`: `grep -qs 'ANTHROPIC_API_KEY'`).
- `claude-task` starts sessions with the key and the auth token variables removed
  (`host/bin/claude-task:72`: `env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN`).
- `devbox-relay` strips every `ANTHROPIC_*` and `CLAUDE_CODE_*` variable from the environment of the
  copy it starts (`host/bin/devbox-relay:439`: `k.startswith(("ANTHROPIC_", "CLAUDE_CODE_"`).
- The Remote Control and relay services unset `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from the
  systemd user manager's environment before they start (`host/systemd/devbox-rc.service:9`: `UnsetEnvironment=ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN`)
  (`host/systemd/devbox-relay.service:7`: `UnsetEnvironment=ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN`).

Residual risk: the setup-time check is a warning, not a block, and looks only at those four files.
A key exported anywhere else (a systemd unit, another dotfile, a tmux session) is not detected.
`UnsetEnvironment` removes only variables that come from the manager's environment, not a key that
a unit file, `~/.claude/settings.json` or the shell sets itself. Nothing scans the environment afterwards.

Recommended: never export the key on the host; run `grep -c ANTHROPIC_API_KEY ~/.bashrc ~/.profile`
after installs, as SKILL.md suggests.

### 6. noVNC or the CDP port exposed

Mitigations present:
- Chrome's debugging port is requested only in `--cdp` mode (`host/bin/devbox-chrome:44`: `--cdp)   ARGS+=(--remote-debugging-port=9222)`) and the script
  expects it on `127.0.0.1` only. It passes no `--remote-debugging-address`, so this relies on Chrome's
  default of loopback; the MCP server reaches it at `127.0.0.1:9222` (`host/20-user-setup.sh:152`: `--cdp-endpoint http://127.0.0.1:9222`).
- `devbox-browser` itself only talks to `127.0.0.1:9222` (`host/bin/devbox-browser:57`: `curl -fs http://127.0.0.1:9222/json/version`).
- The default firewall policy drops incoming traffic (`host/10-root-bootstrap.sh:328`: `ufw default deny incoming`) and after the lockdown only
  `tailscale0` is allowed in. On an iptables host the image's own file ends in an INPUT `REJECT`
  and the bootstrap inserts the tailnet rules before it (`host/lib/iptables-rules.sh:23`: `IPT_DIRECT_SPEC=`). Port 6080 and 9222 are therefore not open to the internet by the
  scripts.

Residual risk:
- The debugging protocol has no authentication: any process of the dev user, any agent, and any
  local forwarding can drive Chrome with all its cookies. Do not forward port 9222 (for example with
  `ssh -R`, which sshd refuses here, or `-L` to another machine).
- Before the lockdown runs, the firewall's allow rules are `OpenSSH` and 41641/udp only
  (`host/10-root-bootstrap.sh:333`: `ufw allow 41641/udp`); 6080 is still not reachable publicly, but only because ufw is on. The scripts do
  not check that ufw stayed enabled.
- Every tailnet device can reach 6080 (see "Trust boundaries").
- On an iptables host the scripts edit IPv4 rules only. The image's `ip6tables` INPUT chain is
  empty and accepts everything: that is harmless while the network has no IPv6, and it must get a
  policy before IPv6 is ever enabled. The provider's own network firewall (Oracle's security list)
  is a second layer that these scripts neither read nor change.

### 7. SMB share abuse

Mitigations present (all in `host/40-file-share.sh`, optional):
- SMB3 only, signing mandatory, encryption required (`host/40-file-share.sh:47`: `server min protocol = SMB3`) (`host/40-file-share.sh:48`: `server signing = mandatory`) (`host/40-file-share.sh:49`: `smb encrypt = required`).
- No guest, no anonymous access, no NetBIOS, no printing (`host/40-file-share.sh:45`: `map to guest = never`) (`host/40-file-share.sh:46`: `restrict anonymous = 2`) (`host/40-file-share.sh:50`: `disable netbios = yes`).
- Only tailnet addresses and localhost are accepted (`host/40-file-share.sh:56`: `hosts allow = 100.64.0.0/10 127.0.0.1`) and everything else is denied
  (`host/40-file-share.sh:57`: `hosts deny = 0.0.0.0/0`).
- Only the owner can use their home share (`host/40-file-share.sh:70`: `valid users = %S`). It is not browseable (`host/40-file-share.sh:68`: `browseable = no`).
- Secret dot-folders are hidden from the share with `veto files` (`host/40-file-share.sh:72`: `veto files = /.ssh/.gnupg/.config/.local/.claude/.claude.json/.oci/.aws/.netrc/.git-credentials/.npmrc/.docker/.kube/`)
  and a folder that holds them cannot be deleted through the share (`host/40-file-share.sh:73`: `delete veto files = no`).
  This closes the direct write path to `~/.ssh/authorized_keys`, and hides `~/.config/devbox` (VNC password, ntfy topic) and `~/.claude` (the login).
- The script tells the user when ufw is not active (`host/40-file-share.sh:93`: `ufw is not active`).
- The share password is separate (`smbpasswd`), chosen by the user.

Residual risk:
- The share exports the home, writable (`host/40-file-share.sh:69`: `read only = no`). The veto list
  is a list of names, not a sandbox: `~/.bashrc`, `~/.profile` and `~/.tmux.conf` are still writable
  and run as the dev user at the next login, and a file with a vetoed name is hidden at every depth,
  so a project's own `.config` or `.claude` folder is hidden too. The Chrome profile
  (`~/.config/devbox-chrome`) is under `.config` and is hidden. An SMB login can still read and
  change every project file. The SMB password therefore still carries nearly the weight of the SSH key.
- `hosts allow` covers the whole 100.64.0.0/10 range, so every tailnet device may try to log in.
- The share's password strength is the user's choice; the scripts set no lockout.

Not tested here: whether a client can create a symbolic link through the share that points into a
vetoed folder (`unix extensions = no` is set, which should prevent it).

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
  deleting (`host/bin/devbox-relay:72`: `do not act: `). That is again an instruction to the model,
  not a command filter.
- A SessionStart hook warns the original session that it was relayed, so the work is not repeated
  (`host/bin/devbox-relay:592`: `do not modify anything, not even to check`).
- `RELAY_DRY_RUN=1` logs without relaying (`host/bin/devbox-relay:53`: `DRY = os.environ.get("RELAY_DRY_RUN")`).

Residual risk:
- There is no on-disk "never relay this session" marker. The way to keep a session stopped is to stop
  it with Escape before leaving, or to stop the service: `systemctl --user stop devbox-relay`
  (`disable --now` to keep it off after a reboot).
- A session whose last state is "waiting" for a permission or a question is relayed after
  `RELAY_WAIT_MIN` minutes of silence, and the copy runs in `auto` permission mode, so it may decide
  that permission itself.
- Nothing in the relay parses commands. The stop-before-sending/publishing/spending/deleting rule is
  the prompt (model judgment) plus Claude Code's own `auto` permission mode. A deletion hidden in a
  script the copy wrote (`shutil.rmtree`), `git clean` or `find -delete` is caught only if the model
  recognises it. The same goes for a send done through a tool. The "check what the interrupted command
  already did" step is also only an instruction, so a step can be repeated.
- What actually limits the damage: everything important is in git and pushed, the nightly backup
  (`restic`), and nothing irreplaceable lives only on the box.
- The relay can SIGTERM the original process when it relays for `auth` or `waiting`
  (`host/bin/devbox-relay:459`: `os.kill(int(pid), signal.SIGTERM)`).

Recommended: finish or explicitly stop sessions that must not continue before closing the desktop
app; keep `devbox-relay` disabled if you do not want any automatic continuation.

## Supply chain

- Several installers are piped to a shell with no checksum: Node's setup script
  (`host/10-root-bootstrap.sh:272`: `-o /tmp/nodesource_setup.sh`) is downloaded then run as root, Tailscale's the same way, and `uv`
  (`host/20-user-setup.sh:55`: `astral.sh/uv/install.sh`) and the Claude installer (`host/20-user-setup.sh:61`: `claude.ai/install.sh`) run as the dev user.
  Only the optional `gatehaul` binary is checked against `SHA256SUMS` (`host/20-user-setup.sh:74`: `sha256sum -c`).
- Google Chrome comes from Google's `.deb` (`host/10-root-bootstrap.sh:297`: `google-chrome-stable_current_${ARCH}.deb`), for amd64 and,
  since 2026, arm64. It is downloaded over HTTPS and not checked against a checksum, then the
  package adds Google's apt repository for updates. On arm64 a failure falls back to Playwright's Chromium.
- The Playwright MCP package is pinned (`host/20-user-setup.sh:18`: `PW_MCP_VERSION="${PW_MCP_VERSION:-0.0.84}"`). The `-y` flag of `npx` installs it without asking.
- `unattended-upgrades` is enabled for security updates (`host/10-root-bootstrap.sh:396`: `Unattended-Upgrade "1"`).

## Summary of recommended settings

| Setting | Effect | Where |
| --- | --- | --- |
| Run `host/30-root-lockdown.sh` | Public port 22 closed, tailnet only (ufw or iptables backend) | (`host/30-root-lockdown.sh:68`: `ufw --force delete allow OpenSSH`) |
| On Oracle, never install ufw | ufw removes `iptables-persistent`, and the host boots with no firewall | (`host/lib/iptables-rules.sh:38`: `detect_fw_backend()`) |
| After an update, run `devbox-browser status` | Shows a screen server that runs without a password | (`host/bin/devbox-browser:40`: `VNC password: OFF`) |
| `SUDO_NOPASSWD=0` | Agents and a stolen key no longer get root directly | (`host/10-root-bootstrap.sh:104`: `case "$SUDO_NOPASSWD" in`) |
| Tailscale ACLs | Limit which tailnet devices reach 22, 445, 6080 | Outside these scripts |
| Disable Tailscale key expiry for the host | The host does not drop out of the tailnet | Tailscale admin console |
| Do not install the SMB share, or make it read only / `~/dev` only | Removes the write path to `authorized_keys` | `host/40-file-share.sh` |
| Passphrase on the SSH key | Not possible with the desktop app's unattended connection | Trade-off, see above |
| Keep `devbox-browser normal` for working sessions only | The debugging port is closed during logins | (`host/bin/devbox-browser:49`: `Chrome restarted in login mode`) |
| `"crossSessionInbound": "hold"` in `~/.claude/settings.json` | Each message between sessions waits for approval; desktop and background sessions then drop them | (`host/20-user-setup.sh:168`: `.crossSessionInbound //= "accept"`) |
| Never export `ANTHROPIC_API_KEY` on the host | Subscription billing, no key to steal | (`host/20-user-setup.sh:42`: `grep -qs 'ANTHROPIC_API_KEY'`) |

## Out of scope

This model does not cover compromise of the provider's hypervisor or console, of Tailscale's
coordination service, or of the Claude service itself; nor vulnerabilities in Chrome, sshd, Samba
or TigerVNC beyond what their configuration shown here prevents.
