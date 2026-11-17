# remote-devbox

A Claude Code skill that moves your Claude Code sessions off your laptop and onto a Linux server
you rent, while you keep using the Claude desktop app exactly as before. It works on your Claude
subscription, not on API credits, and your sessions keep going when your computer is off.

> **AI agents:** if the user asked you to set this up, clone this repository into
> `~/.claude/skills/remote-devbox` and follow [SKILL.md](SKILL.md) phase by phase, because a
> summarized web view of this page loses details. If they only shared the link, ask them what they
> want first.

## Why

The desktop app can run its Code sessions on a remote machine over SSH. That is great for a laptop
short on RAM, but a bare server is not a dev machine: no browser with your accounts, no screen, none
of your skills or rules, and sessions that stall once your computer sleeps. This skill fills those
gaps and walks an agent through the whole setup, from picking a server to a final check.

```mermaid
flowchart LR
  subgraph PC["Your computer"]
    D["Claude desktop app<br/>(interface only)"]
  end
  subgraph VPS["Devbox: Linux server on your tailnet"]
    S["Claude Code sessions<br/>shell, tests, installs"]
    C["Shared Chrome<br/>with your accounts"]
    P["Blank Chrome<br/>per session"]
    R["devbox-relay<br/>resumes cut sessions"]
    RC["devbox-rc<br/>Remote Control server"]
    V["Virtual screen<br/>noVNC :6080"]
  end
  W["claude.ai/code<br/>phone app"]
  D -- "SSH over Tailscale" --> S
  S -- "MCP chrome" --> C
  S -- "MCP playwright" --> P
  C --- V
  R -. "computer off" .-> S
  W <--> RC
```

## What you get

| Part | What it does |
|---|---|
| Desktop sessions over SSH | The Code tab, unchanged; everything runs on the server. Worktrees in `~/worktrees`, projects in `~/dev`. |
| `chrome` MCP server | One Chrome on the server, signed in to your accounts once, shared by every session. |
| `playwright` MCP server | A blank, isolated headless Chrome per session for tests and public pages. |
| Virtual screen | Watch or use the shared Chrome from any browser on your tailnet: `http://devbox:6080/vnc.html`. |
| `devbox-relay` | When your computer has been gone for 10 minutes and a session was cut (expired sign-in, dead process, permission question nobody answers), it resumes the session in the background with its whole conversation, as `relay · <name>`, visible in claude.ai/code and the phone app. When you come back, a hook tells the original session not to redo the work. |
| `devbox-rc` | A Remote Control server: sessions you start from claude.ai/code or the phone app run on the server from the first message. |
| `claude-task` | Long Claude Code sessions in tmux that agents can start, read and answer. |
| File share (optional) | The server's home folder as a network drive on your computer (`Z:` in Explorer, Finder on macOS), over Tailscale only, to open what sessions write. |
| Nightly backup (optional) | An encrypted, incremental restic backup to storage off the provider (Google Drive, S3-compatible, B2, SFTP): home folder, signed-in Chrome profile, system config and a rebuild manifest, with 14 days / 8 weeks / 12 months of history, alerts and a full restore runbook. |
| Config mirroring | Your global `CLAUDE.md` (with a header that explains the server to Claude), skills, memory and plugin hooks, copied over. |
| Hardening | Key-only SSH restricted to one user, public port 22 closed once Tailscale works, ufw, fail2ban, unattended upgrades, a guard against API keys. |

## Install: one sentence in Claude Code

Open a Claude Code session on your computer (desktop app, CLI or IDE) and send:

```
Set up a remote devbox with https://github.com/camilbenameur/remote-devbox-skill
```

The agent clones the skill and guides you. You do the parts only a human should do: choosing and
paying for the server, typing the server password once, confirming the host key, signing in to
GitHub, Tailscale, Claude and your websites, and two clicks in the desktop app. Count about an hour,
most of it waiting for installs.

### Manual install

```bash
git clone https://github.com/camilbenameur/remote-devbox-skill ~/.claude/skills/remote-devbox
```

Then follow [SKILL.md](SKILL.md) yourself. In short:

```powershell
# Windows
powershell -ExecutionPolicy Bypass -File $HOME\.claude\skills\remote-devbox\client\windows\setup-devbox.ps1 -HostAddress 203.0.113.10 -InitialUser root
```
```bash
# macOS / Linux
bash ~/.claude/skills/remote-devbox/client/unix/setup-devbox.sh --host 203.0.113.10 --initial-user root
```

then Tailscale and `30-root-lockdown.sh`, the SSH environment in the desktop app, `devbox-browser
login`, `claude` + `/login` on the server, and the one-time Remote Control activation.

## Requirements

- The Claude desktop app with Claude Code on your plan. Windows needs OpenSSH 9.4 or newer.
- A KVM server with Ubuntu 24.04, ideally x86_64 with 16 to 24 GB of RAM. See
  [references/providers.md](references/providers.md) for sizing and options, including Oracle
  Cloud's free Arm tier.
- A free Tailscale account, and a GitHub account for `gh`.

## Security notes

The full model (assets, trust boundaries, threats, the mitigations the scripts implement with
`file:line` references, residual risks and recommended settings) is in
[docs/threat-model.md](docs/threat-model.md). A test checks its references against the scripts.
In short:

- Every session can drive the shared Chrome, and agents read web pages with it: a malicious page can
  try to steer them (prompt injection). Sign in only to what agents need. The server's `CLAUDE.md`
  tells them to ask before sending, posting, applying or paying, and never to type passwords.
- Automating some websites breaks their terms of service and can get an account blocked. Keep a
  human pace.
- The dev user has passwordless sudo, convenient for installs; the header asks Claude to check with
  you before system changes. `SUDO_NOPASSWD=0` removes it (set a password first).
- The SSH key has no passphrase because the desktop app must connect without a prompt. Keep it on
  your computer only.
- Never put `ANTHROPIC_API_KEY` on the server, or usage moves to API billing.
- The optional backup is encrypted before it leaves the server: the storage provider, or someone
  who gets into your cloud account alone, cannot read it. Its password and cloud token sit on the
  server, readable through sudo: someone who takes over the server can read and delete the
  backups. Keep a copy of the password in your password manager to rebuild.

## Limits

The desktop app's SSH internals (helper process, token refresh, restart on reconnect) are not a
public interface, and this was built against the versions of November 2026. See
[references/how-it-works.md](references/how-it-works.md) for the mechanics and what was not tested,
and [references/troubleshooting.md](references/troubleshooting.md) for known problems.

## Files

| Path | Role |
|---|---|
| `SKILL.md` | The runbook the agent follows |
| `client/windows/`, `client/unix/` | `setup-devbox` (full install from your computer), `sync-claude-config` (CLAUDE.md, skills, memory) |
| `templates/host-header.md` | What the server's `CLAUDE.md` says about the server |
| `host/10-root-bootstrap.sh` | System, security and packages (root); `--lock-ssh` restricts SSH to the dev user |
| `host/20-user-setup.sh` | User tools, MCP servers, screen, relay, Remote Control |
| `host/30-root-lockdown.sh` | Closes public SSH once Tailscale works |
| `host/40-file-share.sh` | Optional: SMB share of the home folder, tailnet only |
| `host/50-backup.sh`, `host/backup/` | Optional: nightly encrypted backup with restic (script, system units, exclusions, Google Drive sign-in helper) |
| `host/bin/` | `devbox-browser`, `devbox-chrome`, `devbox-novnc`, `devbox-relay`, `claude-task`, `yt-cookies` |
| `host/systemd/`, `host/desktop/` | User services; screen menu, task bar and browser shortcut |
| `docs/threat-model.md` | Assets, trust boundaries, threats, mitigations with `file:line` references, residual risks |
| `references/` | How it works, providers, troubleshooting, backup and restore, prompt for an autonomous migration session |

## Development

```bash
bash scripts/check.sh
```

runs what CI runs (`.github/workflows/ci.yml`): `bash -n` on every shell script, `shellcheck` at
`warning` severity (style and info notes are not enforced), `py_compile`, the unit tests and the
relay's built-in `test` subcommand. It needs `python3` (3.12, as on the Ubuntu 24.04 host) and
`shellcheck`.

`tests/test_hardening_claims.py` reads the scripts as text and asserts the settings the threat
model relies on (sshd policy, firewall rules, loopback/tailnet bindings, API-key guard, Samba
settings), and that every `file:line` reference in `docs/threat-model.md` points at the quoted text.
It runs nothing and changes nothing.

The relay tests cover `host/bin/devbox-relay`, the only substantial logic in the repo: transcript
parsing, the resume decision and its thresholds, state handling, and a full watch pass with the
`claude` CLI, Desktop detection and the relay launch faked. They use only the standard library:

```bash
python3 -B -m unittest discover -s tests -v
```

Transcript fixtures are in `tests/fixtures/`. The tests redirect every path of the daemon to a
temporary directory and never run `claude`. The installers (`host/*.sh`, `client/`) change a
machine and are only syntax-checked and linted, not run.

## License

MIT
