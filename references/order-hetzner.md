# Order a Hetzner Cloud server

**Not tested by this project.** The steps come from Hetzner's documentation and public sources,
read on 06/12/2026. Check every field on the live page. Each step says who acts: **(agent)** or
**(user)**. See [guided-mode.md](guided-mode.md).

## Why and when

Hourly billing, no term, a fast network and an API. Limits on 06/12/2026:

- Shared plans stop at 16 GB (CX43 x86: 8 vCPU, 16 GB, 160 GB, about 16.49 EUR a month without
  VAT; CAX31 Arm: about 21.49 EUR). There is no 24 GB shared plan. The next size is 32 GB, and a
  24 GB CPX52 plan is listed by a third-party tracker at about 100 EUR a month; check Hetzner's page.
- Hetzner's order page showed these plans as **currently unavailable** on 06/12/2026. Check stock.
- Prices rose twice in 2026, and Arm is no longer cheaper than x86. An IPv4 address costs a little
  extra.
- Sites: Falkenstein, Nuremberg, Helsinki in the EU; Hillsboro, Ashburn and Singapore elsewhere.

## Steps in the console

1. (user) Sign up at `https://console.hetzner.cloud`: email, card, and possibly an identity or
   phone check (not verified). Create a **Project** for the devbox.
2. (agent) Project > Servers > Add Server. Location = closest to the user. Image = Ubuntu 24.04.
3. (agent) Type: a shared-vCPU plan with 16 GB if in stock. Prefer x86 (Chrome).
4. (agent) Networking: public IPv4 on.
5. (agent) SSH keys > Add SSH key: paste the public key from `setup-devbox --show-key`.
6. (agent) Name = `devbox`. Leave cloud config empty.
7. (agent) Read back every field and the price including VAT. Hourly billing means a mistake
   costs little, but still ask.
8. (user) Click "Create & Buy now".
9. Initial user: `root`. Then Phase 2 with `--initial-user root`. Hetzner's console is a web
   console in the server's page, which can show the host-key fingerprint.

## Optional: the `hcloud` API route

Practical here, and the only provider where full creation by command is. The token is a secret:
it never goes through the chat.

1. (user) In the project: Security > API tokens > Generate API token, permission Read & Write,
   copy it once. Use a **fresh project** for the devbox: tokens are project-scoped.
2. (user) Save it to a local file without echoing it:
   `read -rs T && printf %s "$T" > ~/.hcloud-token && chmod 600 ~/.hcloud-token`
   (Windows PowerShell: paste into `Set-Content -NoNewline $env:USERPROFILE\.hcloud-token`).
3. (agent) Use it as `HCLOUD_TOKEN=$(cat ~/.hcloud-token) hcloud ...` and never print it.
4. (agent) `hcloud ssh-key create --name devbox --public-key-from-file <key.pub>`, then show the
   price (`hcloud server-type list`) and get a yes **before**
   `hcloud server create --name devbox --image ubuntu-24.04 --type <type> --ssh-key devbox
   [--location <loc>]`. Creating a server is a paid action: the user confirms it.
5. (user) When done, delete the token (Security > API tokens) and the file.

If a location has no stock, try another with `--location`. The exact error text was not verified.
