# The devbox's files in the computer's file manager (optional)

Sessions write reports, PDFs and images on the devbox. The desktop app shows them only in its own
file pane, and only inside the session's folders. Offer an SMB share of the dev user's home,
reachable only from the tailnet: SMB3 with signing and encryption, no guest, and the firewall drops
everything that is not on `tailscale0`.

## Steps

1. `ssh -t devbox 'sudo bash ~/devbox-setup/40-file-share.sh <user>'`
2. The user picks a password used only for this share: `ssh -t devbox sudo smbpasswd -a <user>`.
   Make it **unique**: not the user's Linux, Tailscale or Claude password, and not reused anywhere.
3. The user maps it. Windows: `net use Z: \\devbox\<user> /persistent:yes`, user name
   `devbox\<user>` (or Explorer, This PC, Map network drive). macOS: Finder, Go, Connect to Server,
   `smb://devbox/<user>`. If `devbox` does not resolve, use the address from `tailscale ip -4`.
4. Re-run `sync-claude-config` ([SKILL.md](../SKILL.md), Phase 6). It finds the mapped drive
   (`-ShareRoot` / `--share-root` to set it by hand) and adds a rule to the devbox's `CLAUDE.md`:
   next to each file link (an absolute devbox path, which opens in the app's file pane), sessions
   give the file's path on the share as text, for example `Z:\dev\app\report.md`. Links to the share
   itself do not work: the app reads `file://` links as paths on the devbox and drops `vscode://`
   and other schemes.

## What the share hides

`40-file-share.sh` vetoes the secret dot-folders of the home, so they do not appear on the share
and cannot be read or changed through it: `.ssh`, `.gnupg`, `.config`, `.local`, `.claude`, `.oci`
and `.aws`, matched by name at every depth (a project's own `.config` or `.claude` folder is hidden too). The reason: with the SSH key folder visible, the share password would be as good as an
SSH key.

Files keep their Linux owner, so sessions and the user can edit the same files. Remind the user
that anything else on this drive can be read and changed by every session on the devbox, and by
anyone who has the share password.

Problems with the share (credentials loop, path not found, access denied) are in
[troubleshooting.md](troubleshooting.md).
