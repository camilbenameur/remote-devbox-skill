# remote-devbox

<p align="center">
  <img src="docs/hero.png" alt="Close your laptop. Your Claude Code sessions keep working.">
</p>

**Close your laptop. Your Claude Code sessions keep working.**

You tell Claude Code "Set up a remote devbox". It walks you through renting a Linux server and
turns it into the machine where your Claude Code sessions run. Your Claude desktop app stays the
interface, so sessions keep going when your laptop sleeps.

- **Cost:** 0 EUR (Oracle free tier, not always in stock) to about 17 EUR a month (Contabo). No
  API credits: it uses your Claude subscription.
- **You do:** sign up, pay, click Create, sign in to Tailscale and GitHub. About 1 hour, mostly waiting.
- **Claude never** types your passwords or card, solves a captcha, or clicks the final order button.
- **Trust:** MIT, scripts you can read, SSH key-only, and nothing public once Tailscale works. [Security](#security)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/camilbenameur/remote-devbox-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/camilbenameur/remote-devbox-skill/actions/workflows/ci.yml)
![Ubuntu 24.04](https://img.shields.io/badge/Ubuntu-24.04-E95420)

## Install

**You need:** a paid Claude plan with Claude Code and the desktop app, a free Tailscale account, a
GitHub account, an email address and a bank card for the provider (Oracle asks for one even on the
free tier).

Run it from a **local** Claude Code session (desktop app, CLI or IDE) on your own computer. The
devbox does not exist yet. Use one method only (two would install the skill twice).

**1. Ask Claude Code.** Send this sentence:

```
Set up a remote devbox with https://github.com/camilbenameur/remote-devbox-skill
```

**2. Plugin.** Type these two commands yourself in a Claude Code session:

```
/plugin marketplace add camilbenameur/remote-devbox-skill
/plugin install remote-devbox@remote-devbox-skill
```

**3. Clone.**

```bash
git clone https://github.com/camilbenameur/remote-devbox-skill ~/.claude/skills/remote-devbox
```

Count about an hour, mostly waiting for installs.

> **AI agents:** follow [llms.txt](llms.txt), then read [SKILL.md](SKILL.md) fully. A summary of
> this page loses details.

## What setup looks like

The default is guided mode ([details](references/guided-mode.md)):

- Claude opens the provider pages in your browser, explains each step and pre-fills the order form
  with your public SSH key.
- You sign up, pay and click Create.
- Claude bootstraps, hardens and connects the server.
- Claude sets up the shared Chrome and the virtual screen to watch it from your browser.
- A final check confirms that every part works.

Claude never types your passwords or card details, never solves a captcha and never clicks the
final order button. Those steps stay with you.

## Architecture

![Architecture: the desktop app talks to the devbox over SSH on your tailnet](docs/architecture.svg)

- The Claude desktop app is only the interface. It connects to the server over SSH, through
  Tailscale.
- The Claude Code sessions run on the server: shell, tests, installs, git.
- Nothing listens on the public internet except what the provider needs. Services bind to
  loopback or the tailnet.

See [references/how-it-works.md](references/how-it-works.md) for the mechanics.

## What you get

| Part | What it does |
|---|---|
| Sessions over SSH | The desktop Code tab, unchanged. Projects in `~/dev`, worktrees in `~/worktrees`. |
| Chrome | One shared Chrome that agents drive over MCP, plus a blank Chrome per session for tests. |
| Virtual screen | Watch or use the shared Chrome from any browser on your tailnet. |
| `devbox-relay` | When a session on the server is stuck on a question or permission and the desktop app has been gone for 10 minutes, it resumes that session on the server, in the background. The copy is told to stop before sending, publishing, spending or deleting, but that is an instruction to the model, not a filter. Nothing moves from your computer. In 4 weeks of daily use it resumed a session 3 times, each time for a question or permission left unanswered. |
| `devbox-rc` | Remote Control server: sessions started from claude.ai/code or the phone app run on the server. |
| `claude-task` and `notif` | Long sessions in tmux that agents can start and read. `notif` sends a push notification through ntfy. |
| Messages between sessions | Sessions write to each other through local sockets, so a lead session and its workers keep talking while your computer sleeps (`peer-sock`, settings and rules set up for you). |
| Optional | File share of the home folder over Tailscale ([file-share](references/file-share.md)); nightly encrypted backup ([backup](references/backup.md)). |

On non-Oracle hosts the scripts use ufw. On Oracle's Ubuntu image they keep Oracle's own iptables
firewall (detected automatically only on that image; other hosts opt in with `FW_BACKEND=iptables`).

Daily habits are in [references/daily-use.md](references/daily-use.md).

## Which server

Seen in December 2026. Check the live page before you order: prices and stock change.

| Option | Size | Price | Note |
|---|---|---|---|
| Oracle Always Free (arm64) | 2 OCPU, 12 GB per Oracle's docs | 0 EUR | Capacity is a lottery. Not tested end to end as a full devbox. [Order guide](references/order-oracle.md) |
| Contabo | 8 vCPU, 24 GB, 300 GB disk | about 15 to 17 EUR a month, VAT included | The reference devbox. [Order guide](references/order-contabo.md) |
| Hetzner | 8 vCPU, 16 GB | about 16.50 EUR a month | Hourly billing. Out of stock on 06/12/2026. [Order guide](references/order-hetzner.md) |
| OVH VPS-4 | 24 GB | about 20 EUR a month | No order guide yet. Was out of stock on 08/11/2026. |

Contabo's figure includes VAT; the others are ex-VAT or tracker figures. Details, sizing and caveats:
[references/providers.md](references/providers.md).

Real usage of the reference devbox (8 vCPU, 24 GB): about 20 Claude Code sessions plus the shared
Chrome. RAM runs short before CPU does, so prefer RAM.

## When not to use it

- Your work only needs a repository: Claude Code on the web needs no server.
- You already have an always-on machine: Remote Control alone may be enough.
- You need a box a few hours a day: pay-per-use sandboxes cost less.
- You are on Team or Enterprise: look at self-hosted environments first.

## Security

One box holds your subscription session, your signed-in cookies and sudo. Be clear about that.

- Agents read web pages with the shared Chrome. A malicious page can try to steer them (prompt
  injection). Sign in only to what agents need.
- The SSH key has no passphrase, because the desktop app must connect without a prompt. Keep it on
  your computer only.
- Never put `ANTHROPIC_API_KEY` on the server, or usage moves to API billing. The scripts guard
  against it.
- Services listen on loopback or the tailnet. SSH is key-only, and public port 22 is closed once
  Tailscale works.
- The optional backup is encrypted before it leaves the server. Its password sits on the server.
- Automating some websites breaks their terms of service.

Full model, with `file:line` references: [docs/threat-model.md](docs/threat-model.md).

## Limits

- It relies on the desktop app's SSH internals. They are not a public interface. It was tested
  with versions of November and December 2026.
- arm64 is not tested end to end as a full devbox.
- The Oracle firewall helper is unit-tested against a saved copy of the image's rules file, and its
  output parses with `iptables-restore --test`. It has not been applied to a real host yet.
- The Windows client scripts are not covered by CI.

More in [references/how-it-works.md](references/how-it-works.md) and
[references/troubleshooting.md](references/troubleshooting.md).

## Repository map

| Path | Role |
|---|---|
| `SKILL.md`, `llms.txt` | The runbook for the agent, and its install entry point |
| `.claude-plugin/` | Plugin and marketplace manifests |
| `client/windows/`, `client/unix/` | Setup from your computer; sync of CLAUDE.md, skills, memory |
| `host/` | Scripts that run on the server: `10-root-bootstrap.sh`, `20-user-setup.sh`, `30-root-lockdown.sh`, `40-file-share.sh`, `50-backup.sh` |
| `host/bin/`, `host/systemd/` | Helpers (`devbox-browser`, `devbox-relay`, `claude-task`, `notif`, `peer-sock`) and user services |
| `templates/` | What the server's `CLAUDE.md` says about the server |
| `references/` | Order guides, providers, guided mode, daily use, troubleshooting, backup |
| `docs/` | Threat model and architecture |
| `tests/`, `scripts/check.sh` | Tests and the checks CI runs |

## Development

```bash
bash scripts/check.sh
```

This runs what CI runs (`.github/workflows/ci.yml`): `bash -n` and `shellcheck` at `warning`
severity, `py_compile`, the unit tests and the relay's `test` subcommand. It needs `python3`
(3.12) and `shellcheck`.

- `tests/test_hardening_claims.py` reads the scripts as text. It checks the settings the threat
  model relies on and that every `file:line` reference in `docs/threat-model.md` is correct.
- `tests/test_relay.py` covers `host/bin/devbox-relay`: transcript parsing, the resume decision,
  state handling and a full watch pass with `claude` faked. Run it with
  `python3 -B -m unittest discover -s tests -v`.

The installers change a machine, so they are only syntax-checked and linted, not run. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
