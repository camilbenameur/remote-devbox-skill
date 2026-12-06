# Order an Oracle Cloud Always Free VM

Seen on 22/11/2026 (instance created) and 30/11/2026 (resize), region Marseille, from the shared
Chrome of an existing devbox. Oracle changes its console often: labels below are quoted as seen,
they may move. Each step says who acts: **(agent)** or **(user)**. The agent navigates, pre-fills and
reads back. Every step that creates, changes or pays for a cloud resource ends with the user's
click. In link mode, the agent prints the page and the step, and the user does it. See
[guided-mode.md](guided-mode.md).

Contents: What to expect, 1 Sign up, 2 Budget alert, 3 Create instance, 4 Out of host capacity,
5 Public IP, 6 Hand-off to Phase 2, 7 Later (resize, idle reclamation, Free Trial), 8 Console tips.

## What to expect

- Free, but a lottery: capacity ("Out of host capacity") depends on the home region and the hour.
- The VM is **arm64** (Ampere A1). Chrome for Linux arm64 exists since about July 2026 and the
  bootstrap installs it, with Playwright's Chromium as a fallback. A full devbox on arm64 is
  **not tested end to end** by this project.
- Size: Oracle's docs say the Always Free A1 pool is 1,500 OCPU hours and 9,000 GB hours a month,
  which is **2 OCPU / 12 GB** (it was 4 / 24 before mid-June 2026). The reference VM was created at
  2 / 12. On 30/11/2026 the console accepted a resize to 4 OCPU / 24 GB on a Free Trial tenancy.
  Plan for 2 / 12. Treat more as not guaranteed: it may be billed or removed later.
- 200 GB of block storage in total, boot volumes included.
- The home region is permanent, and Always Free VMs can only be created in it.

## 1. Sign up

1. (user) Open `https://www.oracle.com/cloud/free/` > "Start for free". Fill email, name and
   country, confirm the email code, set a password, confirm the phone code.
2. (user) Add a credit card. Oracle verifies it with a temporary hold, normally released by the
   bank in a few days, and no charge. Use a real card and real data, no VPN, no prepaid or virtual
   card: sign-up rejections are common and unexplained ("Error processing transaction").
3. (agent) Explain the **home region** before the user picks it: it cannot be changed. Recommend
   the one closest to the user. Do not promise capacity: no reliable per-region data exists.
4. (user) Choose the home region and finish. Never click **Upgrade** unless you decide to switch
   to Pay As You Go yourself.
5. (user) Sign in to the console `https://cloud.oracle.com`. In guided mode, sign in in the
   browser the agent drives.

6. (agent) Read the console home page: it shows the home region name the user chose. Tell the user
   what you saw.

The sign-up screens were not recorded by this project: the account was created by hand. The steps
above come from Oracle's page and from public reports.

Done when: the console home page is open and shows the home region. If not: ask the user what
Oracle shows. A rejected card or an "Error processing transaction" message means a retry with
another real card, or the Contabo guide ([order-contabo.md](order-contabo.md)). Do not continue.

## 2. Budget alert

1. (agent) Open the menu > Billing & Cost Management > Budgets > Create budget.
2. (agent) Fill: Name = `any-charge`, Description (required) = `alert on any spend`, scope =
   the root compartment, period Monthly, amount = 1.
3. (agent) Alert rule: type "Actual spend", threshold absolute, the user's email as recipient.
4. (agent) Read back name, scope, amount and recipient. Then say "Click Create yourself."
   (user) Click Create. An alert does not always prevent a charge, but it tells you early.
5. (agent) Check that the budget `any-charge` appears in the list.

Done when: the budget is listed. If not: re-open the form and read the error aloud.

## 3. Create instance

Direct page: `https://cloud.oracle.com/compute/instances/create?region=<home-region>`. The user
may have to sign in again: sessions expire.

0. (agent) Before the form, run `bash <skill>/client/unix/setup-devbox.sh --show-key` (Windows:
   `setup-devbox.ps1 -ShowKey`). It creates the key if missing and prints the public line.
1. (agent) Name = `devbox`. Leave the capacity type on the default (on-demand).
2. (agent) Image: the default is Oracle Linux 9. Click **Change image** > Ubuntu (Canonical) >
   "Canonical Ubuntu 24.04" (the aarch64 build on A1) > **Select image**. The first click on the
   card sometimes does not register: retry.
3. (agent) Shape: **Change shape** > Ampere > `VM.Standard.A1.Flex` ("Always Free-eligible") >
   expand the row > Number of OCPUs = 2, memory = 12 GB > **Select shape**. Leave "burstable" off.
   The page may say the instance "might qualify for a limited amount of Always Free" hours.
4. (agent) Security: leave the defaults.
5. (agent) Networking: radio "Create new virtual cloud network" and "Create new public subnet"
   with names of your choice. If "Automatically assign public IPv4 address" is greyed out, continue
   anyway and tell the user: we fix it after creation (section 5). Do not abandon the order.
6. (agent) Add SSH keys: radio "Paste public key", paste the public line printed in step 0
   (see [SKILL.md](../SKILL.md), Phase 1). Oracle images have **no password login**: this key is
   the only way in, and the initial user is `ubuntu`.
7. (agent) Boot volume: the default is about 47 to 50 GB, not recorded exactly. A devbox fills it
   with swap, Chrome and projects: set the custom size to 100 GB if the field is offered. It
   counts against the 200 GB free total. This size was suggested, not tested here.
8. (agent) Leave cloud-init empty (Advanced options). The bootstrap script does the hardening.
9. (agent) Read back every field to the user: name, image (Ubuntu 24.04 aarch64), shape and size,
   key (public), boot volume, public IP (on, or greyed out: fixed in section 5). The "estimated cost" panel shows the boot volume at about
   1.85 EUR a month at list price. It is covered by the free storage.
10. (user) Click **Create** yourself. The instance reached "Running" in about 1.5 minutes.
11. (agent) Read the instance page. The state must be "Running". If it shows "Provisioning" for more
    than 5 minutes, or an error, go to section 4. Tell the user what you saw.

Done when: the instance page says "Running". If not: section 4.

## 4. Out of host capacity

Error text: "Out of host capacity for shape VM.Standard.A1.Flex". It means a temporary lack of free
shapes in your home region. On the reference run it did not occur (Marseille has one availability
domain). Try, in order:

1. Another **availability domain**, if the region has several, with the fault domain unset.
2. A smaller start: **1 OCPU / 6 GB**, then resize later (section 7). The resize also needs
   capacity, and a stopped instance may fail to restart: do not stop it in between. Do NOT run
   Phase 2 on 6 GB: resize to at least 8 GB (2 OCPU / 12 GB) first, which needs capacity too. If
   that fails, take Contabo.
3. Retry later, at another hour. Do not loop through the page more than a handful of times: leave,
   come back.
4. Another provider: offer Contabo (about 17 EUR a month, in stock,
   [order-contabo.md](order-contabo.md)). Quote the price, ask for a yes, then switch.

Done when: an instance is "Running". If not: after a handful of tries, offer Contabo.

**Advanced, the user's choice, never the default**: community scripts retry the launch every few
minutes until capacity appears (for example `oci-arm-host-capacity` and `oci-arm-catcher`, or a
plain OCI CLI loop). They are third-party code that runs with your Oracle credentials and can run
for days. If the user insists: read the script first and pin a commit; use a dedicated,
short-lived credential (`oci session authenticate` gives a token valid for one hour, refreshable up
to 24 hours) or a temporary API key of a dedicated IAM user, deleted afterwards; retry at 5 minutes
or more (shorter gets HTTP 429); one display name; stop the script after success (a leftover script
launched an extra paid instance for one user). The agent never installs or runs it without asking.

## 5. Public IP

Pitfall seen on the reference run: the instance was created **without a public IPv4 address**,
because the switch was greyed out ("You must select a public subnet to assign a public IPv4
address"). Consequence: no inbound access, and no outbound internet on first boot, so cloud-init
failed (`apt` unreachable).

Fix, on the instance page:

1. (agent) Tab **Networking** > the primary VNIC. A banner says "This instance's primary VNIC does
   not have a public IP address".
2. (agent navigates, user clicks Create) Button **Connect public subnet to internet**. It uses the
   VCN's internet gateway, adds route rules, and creates a network security group named
   `ig-quick-action-NSG`. Read back what will be created, then say "Click Create yourself."
3. (agent navigates, user clicks Update) Attached VNIC > IPv4 addresses (or "IP administration") >
   the row's menu > **Edit** > "Public IP type" = **Ephemeral public IP**. Read back the choice,
   then say "Click Update yourself." The address appears within about a minute.
4. (agent) If cloud-init had already failed, nothing to do: the bootstrap script installs its own
   packages over SSH.
5. (agent) The default security list allowed `tcp 22` already. Keep only that: no other ingress.
   Optional, for direct (not relayed) Tailscale paths: `udp 41641`.

Copy the public IP shown under Instance information. Print it in the chat only as far as the next
step needs.

Done when: the instance page shows a public IP. If not: re-read the Networking tab and repeat the
step that did not take. If the user is stuck, stop and ask.

## 6. Hand-off to Phase 2

- (agent) Ask the user to paste the public IP. Check that port 22 answers:
  `nc -vz -w 10 <IP> 22`. Do not use `StrictHostKeyChecking=accept-new`: Phase 2 checks the
  fingerprint. If it times out, go back to section 5.
- Initial user: `ubuntu`. No password exists, so the script needs none: the key pasted at creation
  is used. Run:
  `bash <skill>/client/unix/setup-devbox.sh --host <IP> --initial-user ubuntu`
  (Windows: `setup-devbox.ps1 -HostAddress <IP> -InitialUser ubuntu`).
- Host-key fingerprint check: the script asks you to compare it with the provider's console. On
  Oracle, no easy console path for that was tested. If the user cannot check it, tell them the first
  connection is then trusted on first use, and let them decide.
- Oracle's Ubuntu image has its own firewall (iptables rules loaded at boot). The scripts detect
  it and do not install ufw. See [how-it-works.md](how-it-works.md), "Firewall backends".
- **Rescue**: the image has no password, so the serial console is useless unless the dev user got
  a password before the lockdown (`sudo passwd <user>`). Decide that before Phase 3.

Done when: `nc` reports port 22 open. If not: section 5, then check the security list.

## 7. Later

- **Resize** (reference: 30/11/2026, 2 to 4 OCPU, about 2 minutes): Compute > Instances > the
  instance > top-right **Actions** menu (not the page's "Edit" button, which opens a metadata
  dialog) > **More actions** > **Edit**. In "Shape summary" expand the A1.Flex row, set OCPUs and
  memory. Read back the values, then the user clicks **Save changes** and confirms "Reboot
  instance". Check with `nproc` and `free -h`. Services
  that are not `enabled` stay stopped after the reboot.
- **Idle reclamation**: Oracle may reclaim an Always Free instance when, over 7 days, CPU (95th
  percentile), network and memory are **all** under 20 %. Oracle mails first. A devbox with
  sessions and a relay is usually above that. Any one metric over 20 % is enough. Also sign in to
  the console now and then: dormant accounts can be closed.
- **Free Trial vs Pay As You Go**: the reference account stayed Free Trial. Oracle's docs say
  trial resources above the Always Free pool are not kept after the trial unless you upgrade, and
  that upgrading never charges for Always Free resources. Whether Pay As You Go keeps 4 / 24 free is
  not confirmed by Oracle. Keep the budget alert, look at Billing > Cost analysis, and design for
  loss: the setup is rebuildable by script, with [backups](backup.md).
- Never upgrade, terminate or delete anything on the user's behalf.

## 8. Console tips

- With Playwright, the console renders inside an iframe titled "Content body". Plain selectors
  fail: use `page.locator('iframe[title="Content body"]').contentFrame()`. Page snapshots are
  huge: search them with `grep` for `button|radio|textbox` instead of reading them.
- The console prints many harmless JavaScript errors.
- "Change shape" is the button in the form, not "Select shape", in some states.
- **Session expired**: the console shows the sign-in page. The agent never types the password. Say
  "Your session expired, please sign in again in the same window, then say done", then re-read the
  page.
- Optional, advanced: an OCI CLI profile via `oci session authenticate` lets later changes skip
  the console login. Not set up by this project.
