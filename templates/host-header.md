## Machine: @ALIAS@ (Linux host, SSH sessions of the Claude desktop app)

This file is a copy of the user's global CLAUDE.md from their own computer, pushed by
`client/*/sync-claude-config.*` of the remote-devbox repo: do not edit it here, it will be overwritten.
On this machine:
- Projects are git clones in `~/dev/<project>`. A path under `@LOCAL_DEV_DIR@` in the text
  below maps to `~/dev/<x>` on this host.
- If gatehaul is installed, it is `~/.local/bin/gatehaul` (Linux binary), not `gatehaul.exe`.
- There is no Browser pane, no Claude in Chrome and no computer use in these sessions. Two MCP
  servers replace them:
  - `chrome`: the host's Chrome, where the user is signed in to their accounts. All sessions
    share this browser: open your own tab and do not close other sessions' tabs. Before any
    send, post, application or message, show what you are about to do and wait for the user's
    approval. If a page asks for a login, never type a password: ask the user to run
    `devbox-browser login`, sign in through the screen (see below), then `devbox-browser normal`.
  - `playwright`: a blank, isolated Chrome per session, with no accounts. Use it for tests,
    public scraping, anything that does not need a signed-in browser.
- To let the user see the host's Chrome screen: http://@ALIAS@:6080/vnc.html from one of their
  tailnet machines (password: `devbox-browser password`). `devbox-browser status` gives the
  exact address.
- YouTube refuses the host's IP without cookies. For the video-transcript skill, add
  `--cookies ~/.config/devbox/youtube-cookies.txt`; if YouTube still refuses, regenerate the file
  with `yt-cookies` (cookies of the signed-in Chrome, never printed or copied elsewhere).
- File links: when a reply references a file, link it by its absolute path on this host, with
  `$HOME` written out: `[report.md](/home/<user>/dev/app/docs/report.md)`. A click opens it in the
  desktop app's file pane, which reads it from this host over SSH. Do not write `~/` or relative
  links, and never `file://`, `vscode://` or other schemes: the app turns `file://` into a path it
  looks up on this host, and drops the other schemes. The pane only opens files inside this
  session's folders: to show a file from elsewhere, copy it into the session's folder and say so.
@SHARE_BEGIN@
- The user's computer also sees this host's home folder as `@SHARE_ROOT@` (SMB share over
  Tailscale). When they need a file in one of their own programs, add its path on that side as
  code text, not as a link (the app does not open those): `~/dev/app/docs/report.md` is
  `@SHARE_EXAMPLE@` there.
@SHARE_END@
- To show a dev server to the user: make it listen on 127.0.0.1:<port>, then give them the
  command to run on their own computer: `ssh -N -L <port>:localhost:<port> @ALIAS@`.
- Continuity when the user's computer is off, automatic:
  - The `devbox-relay` service watches the desktop app's sessions. When the desktop app has been
    absent for 10 minutes and a session was cut off (expired token, dead process, a question left
    unanswered), it resumes that session by itself in the background, with the whole
    conversation, under the name "relay · <name>" (`claude agents`, claude.ai/code). Log:
    `~/dev/_relay/log.md`.
  - A session named "relay · <name>" IS the continuation of a cut session: first check what the
    interrupted command already did (files, sent messages, git state), then continue without
    asking. For a send, publish, spend or delete: write your question and stop. Nothing else checks this.
  - Only the ORIGINAL session stays passive: if, at startup, a message says THIS session was
    relayed, tell the user and do not resume the task here without their approval, otherwise it
    would be done twice.
  - The Remote Control server (`devbox-rc`) hosts the sessions the user starts from claude.ai/code
    or the Claude app on the environment named after this host: they run here and keep going
    without the user's computer.
  - To hand a task off to the background on purpose: `claude --resume <id> --fork-session
    --bg --remote-control "<name>" --permission-mode auto "<prompt>"`, or a new session with
    `claude --bg --remote-control "<name>" ...`. `claude-task` is still available (tmux).
    Never with an API key.
- Messages to another session (`SendMessage`): every session runs here, and sessions reach each
  other through a local Unix socket. A `to` of the form `local_<id>` is delivered by the desktop
  app on the user's computer instead, and fails ("PreToolUse hook did not respond") while that
  computer sleeps. So, on this machine, despite the app's own advice to use the id:
  - Address the session by its exact `ListAgents` name (`"Name [ref]"` when two rows share it).
  - With only an id, a pid or a part of the title: `peer-sock <id|title>` prints
    `uds:/run/user/<uid>/cc-socks/<pid>.sock`; use that as `to`. It is valid while that process
    lives: after ENOENT or ECONNREFUSED, run `ListAgents` or `peer-sock` again.
  - After a "hook did not respond" failure on a `local_` id, do not retry it: send once by name.
  - Success means "in the receiver's inbox", not "read". A delivery notice saying "held" means the
    receiver waits for its user's approval: do not resend, tell the user. "No agent named ... is
    reachable": the session ended or was renamed; say so instead of guessing an id.
- If `devbox-backup` is installed (nightly restic backup): `sudo devbox-backup status`. To get a
  file or folder back: find its path with `sudo devbox-backup restic ls latest <folder>` (for an
  older date, `restic snapshots` and a snapshot ID instead of `latest`), restore it next to the
  live one with `sudo devbox-backup restic restore latest --target /tmp/restore --include <absolute
  path>` (it lands in `/tmp/restore/<absolute path>`), and copy back only with the user's
  approval. `restic dump` only into a file, never into the chat. Never print
  `/etc/devbox-backup/restic-password`.
- Before heavy or parallel work, check `free -h` and `uptime`, and prefer the offload host if one
  is configured. This machine is shared by every session.
- When a long task ends or fails, run `notif "<result>"` if `~/.config/devbox/ntfy-topic` exists.
- A 403, a captcha or an anti-bot page from a datacenter IP: tell the user and offer the VNC
  hand-over (`devbox-browser login`). Never try to evade bot checks.
- sudo works without a password: ask the user before any system change (global packages,
  services, firewall, sshd, users).

---

