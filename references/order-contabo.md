# Order a Contabo Cloud VPS

The reference devbox runs on Contabo. It was ordered on 08/11/2026 from the user's computer, and
the order screens were **not recorded**: the steps below follow Contabo's own documentation and the
facts that survive. Check each field on the live page. Each step says who acts: **(agent)** or
**(user)**. In link mode, the agent prints the page and the step. See [guided-mode.md](guided-mode.md).

Contents: What was ordered, Steps, After the order, Rescue console, Pitfalls, Not recorded.

## What was ordered

| | Value on 08/11/2026 |
|---|---|
| Product | Cloud VPS with 8 vCPU, 24 GB RAM, 300 GB disk (290 GB usable) |
| Image | Ubuntu 24.04 |
| Term | 1 month, no commitment |
| Price | 16.80 EUR a month including VAT |
| Initial user | `root` |

**Tell the agent to read the live price, term and setup fee** on the order page, and to quote them
with taxes and commitment. Contabo's cheaper prices usually need a 12 or 24 month term, and a setup
fee may apply to some plans: neither was verified at the time of writing. The plan names change
(this size was "Cloud VPS 8" in November and is listed as "Cloud VPS 30" by some sites in December).

## Steps

Entry URL: `https://contabo.com/en/vps/` (if it redirects, stay on `contabo.com`). **Stop rule:** if
any screen differs from this list (a new field, an add-on checked by default, a setup fee), stop,
describe it and ask. The agent navigates, pre-fills and reads back. Every step that creates,
changes or pays for something ends with the user's click.

0. (agent) Before the order form, run `bash <skill>/client/unix/setup-devbox.sh --show-key`
   (Windows: `setup-devbox.ps1 -ShowKey`). It creates the key if missing and prints the public line.
1. (user) Create the account at `https://my.contabo.com` and verify the email. Then say "done".
   (agent) Check that the control-panel home is visible.
2. (agent) Open the Cloud VPS product page. Choose a size with at least 16 GB of RAM, 24 GB if the
   price allows (see [providers.md](providers.md)).
3. (agent) Select the term. Prefer 1 month for a first try. A longer term is cheaper per month but
   locks the money.
4. (agent) Region: the one closest to the user. Region and storage type choices (SSD or NVMe) were
   not recorded: read them back and ask.
5. (agent) Image: Ubuntu 24.04.
6. (agent) Login. Prefer the key: open Secrets (SSH key) in the panel, fill in the public line from
   step 0, read it back, then the user clicks Save. Select that key for the order. Fallback, only if
   the order form does not offer it: let Contabo set a root password. The user types it only into
   the terminal in Phase 2, never in the chat. (agent) Check that the key name appears in the order
   summary.
7. (agent) Add-ons: decline them. "Auto Backup" is a paid whole-disk add-on, see Pitfalls.
8. (agent) Read back every field to the user: size, term, region, image, login method, add-ons.
   Show the total including VAT and the setup fee if any, and get a yes.
9. (user) Complete checkout (billing details and payment) and click the final order button
   yourself. For payment methods other than a card, the first payment may have to be made by hand
   after the order.

Done when: the order confirmation page is shown. If not: ask the user what the page says. A
rejected card or a verification delay means waiting or another payment method: do not continue.

## After the order

- Contabo emails the **public IP** and, if you did not give a key, the **root password**. Provisioning
  can take a few minutes. The same data is in the panel.
- (agent) Ask the user to paste the public IP from the panel or the email. Do not open their
  mailbox. Never ask for the root password in the chat.
- Initial user: `root`.
- Reachability: `nc -vz -w 10 <IP> 22`. Do not use `StrictHostKeyChecking=accept-new`: Phase 2
  checks the fingerprint.
- Run Phase 2: `bash <skill>/client/unix/setup-devbox.sh --host <IP> --initial-user root`.
- Fingerprint check, two options, and the user chooses: (a) compare it with the output of
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` run in the rescue console (needs the VNC
  password; disable the console again afterwards); (b) accept trust on first use, which is
  acceptable when the IP came from the panel and nothing was rebooted or reinstalled.

Done when: `nc` reports port 22 open. If not: wait and retry. If provisioning takes more than 30
minutes, tell the user to check the panel or contact Contabo support. Do not continue.

## Rescue console

Contabo's console is a VNC connection, reached through the control panel with a separate VNC
client, not a web page. One review says there is no in-browser console: check the panel. Its
password is set in the panel (menu labels not verified: look for VNC credentials / "VNC Password").

- Set the VNC password and **test the console once** before you need it.
- The console is the way back in if the firewall or sshd breaks, and the only way after Phase 3 if
  the Tailscale key expires.
- Providers' rescue consoles are internet-facing. On 14/11/2026 Contabo emailed that an intrusion
  into its systems had been detected and that console VNC passwords were reset. **Disable the VNC
  console when you do not use it**, turn on 2FA on the account, and re-enable it only to recover.
  Only the user can do this in the panel.

## Pitfalls

- **No zram**: `modprobe zram` fails on Contabo's kernel. The bootstrap skips zram and keeps the
  swap file.
- **cloud-init error at boot** from Contabo's own `bootcmd`: harmless.
- **apt lock** right after the first boot: cloud-init is still running. The bootstrap waits.
- **"Auto Backup" email**: a paid add-on of Contabo (whole-disk image on the same provider). It is
  unrelated to this skill's [backup](backup.md) and can be ignored. Its price was not confirmed.
- **Contabo-specific files**: when you restore a backup on another provider, do not restore
  `/etc/hosts` and `/etc/cloud` (`manage_etc_hosts: True`), the static-route cron entry,
  `/etc/fstab` (label `cloudimg-rootfs`) or `/etc/sudoers.d/90-cloud-init-users` blindly.
- **Load**: a 24 GB, 8 vCPU plan runs about 20 sessions plus Chrome, but swap is in steady use. See
  [daily-use.md](daily-use.md), Housekeeping.
- Performance reviews are mixed (steal time, slow support). Check `vmstat 1` (the `st` column) in
  the first days.

## Not recorded

Region, storage type, add-ons, whether a key was given at order, the exact panel labels, and the
setup fee. Ask the user or read the order confirmation before you write them down as facts.
