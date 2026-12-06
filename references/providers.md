# Choosing a server

Seen on 06/12/2026. Prices and stock change often, and some provider pages were not readable when
this was written (Contabo and Oracle's marketing pages returned errors), so several figures come from
third-party pages. **Always read the live order page, and quote the price with taxes and the
commitment period.** Prices below are "about", per month, without VAT unless noted.

Contents: What to look for, Comparison, Per provider, Sizing from real use, Architecture, At order time.

## What to look for

| Need | Minimum | Comfortable |
|---|---|---|
| RAM | 8 GB: one or two sessions and Chrome | 16 to 24 GB: many sessions, Chrome tabs, test suites |
| CPU | 2 vCPU | 4 to 8 vCPU |
| Disk | 80 GB | 200 GB or more (projects, worktrees, caches) |
| OS | Ubuntu 24.04 LTS | |
| Architecture | x86_64 | x86_64, or arm64 (see below) |
| Rescue | a console (VNC, serial or web) from the provider | |
| Location | close to the user, for a snappy interface | |

Prefer more RAM over more CPU.

## Comparison

| Option | Plan | vCPU / RAM / disk | Price, about | Notes |
|---|---|---|---|---|
| Oracle Always Free | A1.Flex (Arm) | 2 OCPU / 12 GB, 200 GB block in total | 0 | Capacity lottery, idle reclamation, card needed. Order steps: [order-oracle.md](order-oracle.md) |
| Contabo | Cloud VPS, 24 GB size | 8 / 24 GB / 300 GB (290 GB usable) | 16.80 EUR incl. VAT, monthly (08/11/2026); about 14 EUR on a 12-month term, third-party | Best RAM per euro. Steps: [order-contabo.md](order-contabo.md) |
| Contabo | Cloud VPS, 12 GB size | 6 / 12 GB / 100 GB | about 7 to 8.50 | Third-party figures |
| Hetzner | CX43 (x86) | 8 / 16 GB / 160 GB | 16.49 | Out of stock on 06/12/2026. Hourly billing. Steps: [order-hetzner.md](order-hetzner.md) |
| Hetzner | CAX31 (Arm) | 8 / 16 GB / 160 GB | 21.49 | Same stock note. No 24 GB shared plan exists |
| OVHcloud | VPS-4 | 8 / 24 GB / 200 GB | about 20 EUR (EU tracker); 23.37 USD on the US page | Unlimited traffic EU and North America. Was out of stock on the whole range on 08/11/2026. Initial user `ubuntu` |
| Netcup | 16 GB tier | 16 GB | about 22.60, 12-month term required | Manual sign-up checks reported |
| Hostinger | KVM 4 | 16 GB | 12.99 USD intro, 28.99 USD at renewal | Price doubles after the first term |

RAM per euro, roughly: Contabo 24 GB about 1.7 GB per EUR; OVH VPS-4 about 1.2; Hetzner CX43 about
1.0; Netcup 16 GB about 0.7.

## Per provider

**Oracle Cloud Always Free.** Oracle's docs say 1,500 OCPU hours and 9,000 GB hours a month for A1
instances, which is 2 OCPU / 12 GB. It was 4 / 24 until mid-June 2026. The reference VM was created
at 2 / 12, and the console accepted a resize to 4 / 24 on a Free Trial tenancy on 30/11/2026: plan
for 2 / 12, treat more as not guaranteed. Home region is permanent. Idle instances can be reclaimed
(7 days with CPU 95th percentile, network and memory all under 20 %). Whether Pay As You Go keeps
4 / 24 free is not confirmed by Oracle. Set a 1 USD budget alert and never click Upgrade by habit.
Sources: [Oracle Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm),
[InfoQ, 03/07/2026](https://www.infoq.com/news/2026/07/oracle-cloud-free-tier-limits/).

**Contabo.** Large RAM for the price. Slower support and mixed performance reviews. The kernel has
no zram. Used for the reference devbox. Sources (third-party):
[eucloudcost](https://www.eucloudcost.com/providers/contabo/),
[vpslocate](https://vpslocate.com/providers/contabo.html). Check the setup fee and the term on the order page.

**Hetzner.** Fast, simple, hourly, with an API. 16 GB is the largest shared plan. Sources:
[cost-optimized plans](https://www.hetzner.com/cloud/cost-optimized/),
[price rises in 2026](https://northflank.com/blog/hetzner-cloud-server-price-increases).

**OVHcloud.** The boring 24 GB alternative to Contabo. Sources:
[OVH US VPS page](https://us.ovhcloud.com/vps/vps-cloud/), [trackvps](https://trackvps.com/ovh-vps).

Any other KVM provider works if it meets the table above. Avoid OpenVZ and LXC containers: systemd
user services, swap and Tailscale may not work there.

## Sizing from real use

The reference devbox (Contabo, 8 vCPU / 24 GB, ordered 08/11/2026, 16.80 EUR a month including
VAT, monthly) after four weeks:

- about 20 Claude Code processes (about 4.8 GB, about 240 MB each) and the shared Chrome with its
  38 processes (about 3.9 GB);
- swap in steady use (about 6 of 8 GB), uptime 27 days, load above the core count at times;
- 19 out-of-memory kills in 4 weeks, 7 of them of the shared Chrome (every open tab was lost).

So: **16 to 24 GB is the useful range, and RAM matters more than CPU.** 8 GB works for one or two
sessions. Plan a second machine for heavy compute (see [daily-use.md](daily-use.md)) and check
`free -h` before parallel work. Upgrading RAM later is usually possible in place; downgrading
usually means a new server.

## Architecture

- x86_64 is the tested path.
- arm64 (Oracle A1, Hetzner Arm): Google Chrome now has an official Linux arm64 package
  (`https://dl.google.com/linux/direct/google-chrome-stable_current_arm64.deb`, since about July
  2026). The bootstrap installs it on arm64 and falls back to Playwright's Chromium. A full devbox
  on arm64 is **not tested end to end**. Binaries of the user's own tools must be arm64 too.

## At order time

- Pick Ubuntu 24.04. If an SSH key field exists, paste the key from `setup-devbox --show-key`.
- Note the public IP, the initial user and, if the provider sets one, the root password (shown or
  emailed). Oracle has no password: key only, user `ubuntu`.
- Quote the price with taxes and the commitment, and get the user's yes before they pay.
- Rescue consoles are internet-facing: set the password and test the console once, then disable it
  when you do not use it (Contabo emailed about an intrusion into its systems on 14/11/2026).
