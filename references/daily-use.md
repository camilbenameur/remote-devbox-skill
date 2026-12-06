# Daily use

Practices from four weeks of real use of the reference devbox. Everything here is generic.

Contents: 1 Basics, 2 Scheduled and unattended sessions, 3 Phone alerts, 4 Memory and housekeeping,
5 A second machine for heavy compute, 6 Sites that block the server, 7 The shared Chrome,
8 Windows client notes.

## 1. Basics

- See a dev server: run it on `127.0.0.1:<port>` on the devbox, then on the computer
  `ssh -N -L <port>:localhost:<port> devbox` and open `http://localhost:<port>`. Windows: see
  section 8 for ports.
- Long task in tmux: `claude-task start <name> ~/dev/<project> "<prompt>" [--rc] [--mode auto]`,
  then `claude-task list | show | send | stop`; `tmux attach -t ct-<name>` (Ctrl+b d to leave).
- Hand a session to the background on purpose:
  `claude --resume <id> --fork-session --bg --remote-control "<name>" --permission-mode auto "<prompt>"`.
- Sessions that message each other (a lead and its workers): address them by `ListAgents` name, or
  by the `uds:` address `peer-sock <title|id>` prints, never by a `local_` id, which only works while
  the computer is awake ([how-it-works.md](how-it-works.md), "Messages between sessions").
- Relay activity: `ssh devbox devbox-relay status`, log in `~/dev/_relay/log.md`.
- Open a file a session wrote: the mapped drive of [file-share.md](file-share.md).
- Backup: `sudo devbox-backup status`; restore one folder next to the live one with
  `sudo devbox-backup restic restore latest --target /tmp/r --include <path>`
  ([backup.md](backup.md)).
- Update tools: `PW_MCP_VERSION=<v> INSTALL_GATEHAUL=1 GATEHAUL_VERSION=<tag> bash ~/devbox-setup/20-user-setup.sh`.
  After a change to a unit file, `systemctl --user daemon-reload` and restart the unit, and check the
  running process, not the file (for example `ps -o args -C Xtigervnc`): a running server keeps its
  old command line until it restarts.
- A powered-off server is usually still billed.
- The desktop app's engine on the devbox stops when no app has connected for 30 days. Reconnecting
  starts it again.

## 2. Scheduled and unattended sessions

To run something later or every day, use `cron` and `claude-task`. Never `sleep` inside a session.
The pattern below ran daily jobs and one-shot publications for weeks.

1. A cron line starts a small wrapper. The wrapper runs
   `claude-task start <name> <dir> "<instruction>" --mode auto --model sonnet --rc`.
2. **The approval is quoted and scoped.** The instruction contains the user's explicit approval word
   for word, and says what it covers: "this approval covers this one report and nothing else".
   Sending, publishing, spending and deleting never come from a vague standing permission.
3. **Guards in the wrapper** (a shell script of a few lines each):
   - a `STOP` or `CANCEL` file: when it exists, the wrapper exits and sends a `notif`;
   - a `done` flag file written by the session when the job succeeded, so a second run does not
     repeat it;
   - for a one-shot job, the wrapper deletes its own cron line first, and refuses to run before
     the allowed date;
   - single instance: use a fixed session name (`claude-task` refuses an existing one) or `flock`.
     Two watchers started by cron every few minutes once ran together for four days and held 500 MB;
   - the session itself checks the real state (for example the "published" page) before any retry,
     retries at most twice, and never does the irreversible step twice.
4. **Start check.** A long instruction used to be cut by the tty (see
   [troubleshooting.md](troubleshooting.md)), and Claude never started, silently. After launching,
   the wrapper waits 90 seconds, asks tmux for the pane's current command
   (`tmux display -p -t ct-<name> '#{pane_current_command}'`), and if it is not `claude` it runs
   `notif -p 4 "<name> did not start"` and exits with an error.
5. **Crash reconcile rule.** If the wrapper finds yesterday's session still alive after about 20
   hours, it treats it as crashed: close it, notify, and start the new run with the instruction
   "reconcile first: re-read yesterday's confirmed results and mark them done". A half-finished run
   is then neither lost nor repeated. Skip the new run if the old one is younger than 20 hours (the
   longest legitimate run seen was about 7.5 hours).
6. The session uses its own browser tab, closes it at the end, and ends with one `notif` carrying
   the result or the reason for failure.
7. A second manual run on the same day writes `<date>-2` instead of overwriting.

## 3. Phone alerts

`notif` (ntfy) sends a push to the user's phone: `notif [-t title] [-p 1-5] [-c url] message`.
The topic is in `~/.config/devbox/ntfy-topic` (mode 600): it is the only secret, so use 16 or more
random characters and never print it. Set it up in [SKILL.md](../SKILL.md), Phase 7.

Do not rely on Remote Control's own push for unattended jobs: on two days a daily job's verdict
never reached the phone because Remote Control was not active. Send `notif` when a long task ends or
fails, when a backup fails, and from the scheduled wrappers above.

## 4. Memory and housekeeping

A 24 GB devbox looks bigger than it is. Each Claude Code process is about 240 MB, each open desktop
conversation with a Chrome MCP server about 0.9 GB, and the shared Chrome can reach 7 to 8 GB after
days of tabs. Symptoms and cures are in [troubleshooting.md](troubleshooting.md), "Memory".

- Before parallel agents or a heavy job: `free -h` and `uptime`. A rough gate: about 4 GB available
  and a load below the core count.
- Archive idle desktop conversations: each keeps MCP servers and child processes alive. A parent
  and its child sessions are archived together.
- Stop finished `claude-task` sessions (`claude-task list`, `claude-task stop <name>`): they keep a
  shell and sometimes a process.
- Start preview and dev servers under a name, bind them to `127.0.0.1`, and stop them when done.
  Find the old ones: `ps -eo rss,etime,args --sort=-rss | head -15`.
- Restart the shared Chrome about weekly when nobody is mid-task: `systemctl --user restart
  devbox-chrome`. Tabs do not survive a restart or an out-of-memory kill: after any browser error,
  agents list the tabs again.
- `claude agents` lists background sessions. The file `~/.claude/jobs/pins.json` only grows: remove
  the ids of finished relays now and then.

## 5. A second machine for heavy compute

Anything that runs more than a few minutes or uses several cores should not run on the devbox,
which is shared by every session. Offload it.

- **Own machine** (a free Oracle VM, a cheap second VPS). The pattern: `rsync` the project to a
  folder on the other machine (without `.git`, virtual environments and large data), start the
  command in the background with `nice -n 15`, keep the log, pull back the results. Write small
  helpers for `run`, `ps`, `log <id>`, `wait <id>`, `pull <path>` and `info` (cores, RAM, load).
  One large job at a time: look at `ps` first, another session may hold the machine. Use at most the
  cores you have. Never stop or restart services that already run on that machine, and do not
  create a second free VM. Binaries must match its architecture. One core of the reference Oracle VM
  ran a benchmark in 22 s against 49 s on the loaded devbox.
- **Codespaces**: [gatehaul](https://github.com/camilbenameur/gatehaul) runs builds and tests in the
  user's own GitHub Codespaces, as asynchronous jobs, and checks patches before they touch the
  tree. It is optional (`-Gatehaul` / `--gatehaul` in the setup scripts).

Write the rule in the home project instructions (a `CLAUDE.md` in `~/dev`) so every session follows it.

## 6. Sites that block the server

Many sites refuse datacenter IP ranges: HTTP 403, a Cloudflare or similar anti-bot page, or a ban
after a few pages. Google refuses to sign in to a Chrome that a program controls. What worked, in
order:

1. **Hand-over.** `devbox-browser login`, the user opens the screen (`http://devbox:6080/vnc.html`),
   ticks the check or signs in, then `devbox-browser normal`. Chrome usually keeps the validation
   for a few hours. Never bypass a captcha programmatically.
2. **Sign in with email and password** on the site instead of "Continue with Google". The user does
   it on the screen.
3. **Temporary Tailscale exit node through the user's own computer**, for sites that accept only
   residential IPs. It is a system change: ask first and give the warnings.
   - The user enables "Run exit node" in the Tailscale app on their computer, then approves it in
     the admin console (Machines > the computer > Edit route settings > Use as exit node).
   - On the devbox: `sudo tailscale set --exit-node=<node-ip> --exit-node-allow-lan-access=true`.
     Immediately create a systemd timer that runs `tailscale set --exit-node=` after 30 minutes, so
     the exit node reverts by itself. Check with `curl -4 -s ifconfig.me`. Revert early with
     `sudo tailscale set --exit-node=` and stop the timer.
   - Warnings: **all** devbox traffic (other sessions, backup, cron) leaves through the user's home
     connection and data plan; if the computer sleeps, the devbox loses internet until the revert;
     SSH over Tailscale keeps working; an iPhone cannot be an exit node. Do not advise paid
     residential proxies: they send identity data through a stranger.
4. **Stop.** If a site bans after a few pages, stop: continuing can get the user's account banned.
   Use another source, such as a public archive. Do not bulk-read sites that fingerprint.

## 7. The shared Chrome

- Open your own tab. Do not close other sessions' tabs. Close only the ones you opened, and say so.
- When you need the user (login, captcha), leave your tab open on exactly that page and tell them
  which tab.
- **Show, then act.** Before a send, post, application or message, show what you are about to
  submit (a screenshot or the text) and wait for the user's approval.
- Rich editors (social networks and similar) drop blank lines when you paste. Insert the text
  paragraph by paragraph, then diff the text on screen against the source before you submit. For
  scheduled sends, check the time zone and look at the "scheduled" list afterwards.
- Never type a password: ask the user to run `devbox-browser login`.

## 8. Windows client notes

- Windows can reserve whole ranges of local ports (Hyper-V, WSL). If `ssh -N -L 3000:localhost:3000`
  fails with a bind or permission error, list them: `netsh interface ipv4 show excludedportrange
  protocol=tcp`, and pick a local port outside (4310, 5173 and 8080 worked on one machine).
- Use `127.0.0.1` in URLs, not `::1`: Node can be refused on the IPv6 loopback (EACCES).
