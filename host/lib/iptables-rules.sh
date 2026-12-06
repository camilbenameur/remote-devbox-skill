#!/usr/bin/env bash
# iptables-rules.sh: helpers for hosts whose firewall is the image's own iptables file
# (/etc/iptables/rules.v4, loaded at boot by netfilter-persistent), such as the Oracle Cloud
# Ubuntu images, instead of ufw. Sourced by 10-root-bootstrap.sh and 30-root-lockdown.sh.
#
# File functions take the path of a rules file (iptables-save format) and edit it in place, so the
# text transformations can be tested without root (tests/test_iptables_rules.py). They only ever
# edit the *filter table's INPUT chain, and never the OUTPUT chain or the InstanceServices chain:
# Oracle uses those for the metadata service and the boot volume.
#
# Live functions change the running rules one rule at a time (iptables -I / -D). The scripts never
# run "netfilter-persistent reload": a reload replaces every chain with the file, which drops the
# chains that fail2ban and tailscaled add at run time.
#
# Not set -e on purpose: this file is sourced, the caller decides.

IPT_RULES_V4="${IPT_RULES_V4:-/etc/iptables/rules.v4}"
DEVBOX_FW_FILE="${DEVBOX_FW_FILE:-/etc/devbox/fw-backend}"

# The two rules the devbox adds, without their "-A INPUT" prefix. The comments make them
# recognisable and idempotent.
IPT_TAILNET_SPEC='-i tailscale0 -m comment --comment devbox-tailnet -j ACCEPT'
IPT_DIRECT_SPEC='-p udp -m udp --dport 41641 -m comment --comment devbox-tailscale-direct -j ACCEPT'

_pkg_installed() { dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q '^install ok installed'; }

# oracle_image: succeeds on an Oracle Cloud image (its rules file carries the InstanceServices chain).
oracle_image() {
  [ -f "$IPT_RULES_V4" ] && grep -q '^:InstanceServices' "$IPT_RULES_V4"
}

# detect_fw_backend: prints "ufw" or "iptables".
#   1. FW_BACKEND=ufw|iptables, when set.
#   2. The choice recorded by an earlier run of 10-root-bootstrap.sh ($DEVBOX_FW_FILE).
#   3. iptables on an Oracle image, ufw everywhere else.
# A non-Oracle host that already uses iptables-persistent is NOT switched automatically: the
# bootstrap stops and asks for an explicit FW_BACKEND (installing ufw would remove that package).
detect_fw_backend() {
  case "${FW_BACKEND:-}" in
    ufw|iptables) printf '%s\n' "$FW_BACKEND"; return 0 ;;
    "") ;;
    *) echo "FW_BACKEND must be ufw or iptables (got: $FW_BACKEND)" >&2; return 1 ;;
  esac
  if [ -f "$DEVBOX_FW_FILE" ]; then
    case "$(tr -d '[:space:]' < "$DEVBOX_FW_FILE")" in
      ufw) echo ufw; return 0 ;;
      iptables) echo iptables; return 0 ;;
    esac
  fi
  if oracle_image; then echo iptables; else echo ufw; fi
}

# _filter_input: prints the INPUT lines of the *filter table of FILE (iptables-save format).
_filter_input() {
  awk '/^\*/ { t = $0 } t == "*filter" && /^-A INPUT / { print }' "$1"
}

# has_tailnet_rule FILE: the file accepts INPUT traffic arriving on tailscale0. FILE may be a
# rules file or "iptables -S INPUT" output.
has_tailnet_rule() {
  grep -Eq '^-A INPUT( .*)? -i tailscale0( .*)? -j ACCEPT$' "$1"
}

# has_direct_rule FILE: the file accepts Tailscale's direct UDP port.
has_direct_rule() {
  grep -Eq '^-A INPUT( .*)? --dport 41641( .*)? -j ACCEPT$' "$1"
}

# has_public_ssh_rule FILE: an INPUT rule accepts port 22 from anywhere (any interface other than
# lo or tailscale0), including "--dports 22,80" style rules.
has_public_ssh_rule() {
  awk '
    /^-A INPUT / && /-j ACCEPT$/ && /--dports? ([0-9:]+,)*22(,[0-9:]+)*( |$)/ \
      && !/ -i (tailscale0|lo)( |$)/ { found = 1 }
    END { exit found ? 0 : 1 }
  ' "$1"
}

# input_closed FILE: the INPUT chain ends closed: policy DROP, or an unconditional
# "-A INPUT -j REJECT|DROP" rule. FILE may be a rules file or "iptables -S INPUT" output.
input_closed() {
  awk '
    /^\*/ { t = $0 }
    (t == "" || t == "*filter") && /^(:INPUT DROP|-P INPUT DROP)/ { closed = 1 }
    (t == "" || t == "*filter") && /^-A INPUT -j (REJECT|DROP)( |$)/ { closed = 1 }
    END { exit closed ? 0 : 1 }
  ' "$1"
}

# add_tailnet_rules FILE: inserts the tailnet and tailscale-direct ACCEPT rules into the *filter
# table, just before the first unconditional "-A INPUT -j REJECT|DROP" line, once. Returns 1, file
# unchanged, when the file has no *filter table or its INPUT chain is not closed that way (adding
# ACCEPT rules to an open chain would only hide that the host has no firewall).
add_tailnet_rules() {
  local file="$1" tmp
  [ -f "$file" ] || { echo "no such file: $file" >&2; return 1; }
  grep -q '^\*filter' "$file" || { echo "$file has no *filter table" >&2; return 1; }
  local need_tailnet=1 need_direct=1
  grep -qF -- '--comment devbox-tailnet ' "$file" && need_tailnet=0
  grep -qF -- '--comment devbox-tailscale-direct ' "$file" && need_direct=0
  [ "$need_tailnet" -eq 1 ] || [ "$need_direct" -eq 1 ] || return 0
  tmp="$(mktemp)"
  awk -v tn="$need_tailnet" -v dr="$need_direct" \
      -v r1="-A INPUT $IPT_TAILNET_SPEC" -v r2="-A INPUT $IPT_DIRECT_SPEC" '
    /^\*/ { t = $0 }
    !done && t == "*filter" && /^-A INPUT -j (REJECT|DROP)( |$)/ {
      if (tn == 1) print r1
      if (dr == 1) print r2
      done = 1
    }
    { print }
    END { exit done ? 0 : 3 }
  ' "$file" > "$tmp"
  local rc=$?
  if [ "$rc" -ne 0 ]; then
    rm -f "$tmp"
    echo "$file: the INPUT chain of the filter table has no final REJECT or DROP rule" >&2
    return 1
  fi
  cat "$tmp" > "$file"   # same inode and mode as the original
  rm -f "$tmp"
}

# drop_public_ssh FILE: removes the *filter INPUT rule(s) that accept tcp port 22 from anywhere
# ("--dport 22"), and nothing else. Returns 2, file unchanged, when port 22 is also opened by a
# multi-port rule ("--dports 22,80"): that rule has to be edited by hand.
drop_public_ssh() {
  local file="$1" tmp
  [ -f "$file" ] || { echo "no such file: $file" >&2; return 1; }
  if _filter_input "$file" | grep -Eq -- '--dports ([0-9:]+,)*22(,[0-9:]+)*( |$)'; then
    echo "$file opens port 22 in a --dports rule: edit that rule by hand" >&2
    return 2
  fi
  tmp="$(mktemp)"
  awk '
    /^\*/ { t = $0 }
    t == "*filter" && /^-A INPUT / && /-j ACCEPT$/ && /--dport 22( |$)/ && !/ -i (tailscale0|lo)( |$)/ { next }
    { print }
  ' "$file" > "$tmp"
  cat "$tmp" > "$file"
  rm -f "$tmp"
}

# --- live rules (root) -----------------------------------------------------------------------

# live_add_tailnet_rules: adds the two rules to the running INPUT chain, at the top, if missing.
live_add_tailnet_rules() {
  local spec
  for spec in "$IPT_TAILNET_SPEC" "$IPT_DIRECT_SPEC"; do
    # shellcheck disable=SC2086  # the specs are fixed strings without quotes
    iptables -C INPUT $spec 2>/dev/null || iptables -I INPUT 1 $spec
  done
}

# live_drop_public_ssh: deletes, from the running INPUT chain, the rules that accept tcp port 22
# from anywhere ("--dport 22"). Refuses (returns 2) a rule it cannot parse safely.
live_drop_public_ssh() {
  local line words
  while IFS= read -r line; do
    case "$line" in *\"*|*\'*) echo "cannot parse: $line" >&2; return 2 ;; esac
    read -ra words <<<"${line#-A INPUT }"
    iptables -D INPUT "${words[@]}"
  done < <(iptables -S INPUT | awk '/^-A INPUT / && /-j ACCEPT$/ && /--dport 22( |$)/ && !/ -i (tailscale0|lo)( |$)/')
}

# minimal_rules_v4 FILE: writes a baseline rules file (what the Oracle image ships, without
# InstanceServices): established, icmp, loopback, ssh, then reject. Used only when
# FW_BACKEND=iptables is chosen on a host that has no rules file and no live INPUT rules.
minimal_rules_v4() {
  cat > "$1" <<'RULES'
*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT ACCEPT [0:0]
-A INPUT -m state --state RELATED,ESTABLISHED -j ACCEPT
-A INPUT -p icmp -j ACCEPT
-A INPUT -i lo -j ACCEPT
-A INPUT -p tcp -m state --state NEW -m tcp --dport 22 -j ACCEPT
-A INPUT -j REJECT --reject-with icmp-host-prohibited
-A FORWARD -j REJECT --reject-with icmp-host-prohibited
COMMIT
RULES
}
