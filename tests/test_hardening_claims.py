"""Static checks of the hardening claims made in docs/threat-model.md.

Nothing here runs a script or touches the system: the tests read the files of the repository and
assert that the settings the threat model relies on are present, and that every `path:line`
reference of the document still resolves and points at the quoted text.

Run: python3 -B -m unittest discover -s tests
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = "docs/threat-model.md"

# A reference in the document: (`path:42`: `quoted text`) or (`path:42-45`: `quoted text`).
REF_RE = re.compile(r"\(`([A-Za-z0-9_./-]+):(\d+)(?:-(\d+))?`: `([^`]+)`\)")
# Any backticked path:line, quoted or not: used to catch references written without a quote.
LOOSE_REF_RE = re.compile(r"`[A-Za-z][\w.-]*/[\w./-]+:\d+(?:-\d+)?`")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def check_references(text, root=ROOT):
    """Return a list of error strings for the references of `text` (empty when all are valid)."""
    errors = []
    refs = list(REF_RE.finditer(text))
    if len(LOOSE_REF_RE.findall(text)) != len(refs):
        errors.append("a path:line reference has no quoted fragment, or is malformed")
    for m in refs:
        path, first, last, quote = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        last = int(last) if last else first
        full = os.path.join(root, path)
        if not os.path.isfile(full):
            errors.append(f"{path}: no such file")
            continue
        with open(full, encoding="utf-8") as f:
            lines = f.read().split("\n")
        if not 1 <= first <= last <= len(lines):
            errors.append(f"{path}:{first}-{last}: outside the file ({len(lines)} lines)")
            continue
        if quote not in "\n".join(lines[first - 1:last]):
            errors.append(f"{path}:{first}: `{quote}` not found on the referenced line(s)")
    return errors


class ThreatModelReferences(unittest.TestCase):
    def test_every_reference_resolves(self):
        self.assertEqual(check_references(read(DOC)), [])

    def test_document_has_references(self):
        # Guards against a regex change that silently matches nothing.
        self.assertGreaterEqual(len(REF_RE.findall(read(DOC))), 40)

    def test_wrong_line_is_detected(self):
        text = read(DOC)
        m = REF_RE.search(text)
        bad = text.replace(f"{m.group(1)}:{m.group(2)}", f"{m.group(1)}:{int(m.group(2)) + 1}", 1)
        self.assertTrue(check_references(bad))

    def test_wrong_quote_is_detected(self):
        text = read(DOC)
        m = REF_RE.search(text)
        bad = text.replace(f"`{m.group(4)}`)", "`text that is not there`)", 1)
        self.assertTrue(check_references(bad))

    def test_missing_file_and_missing_quote_are_detected(self):
        self.assertTrue(check_references("(`host/nope.sh:1`: `x`)"))
        self.assertTrue(check_references("see `host/10-root-bootstrap.sh:44` alone"))
        self.assertTrue(check_references("(`host/10-root-bootstrap.sh:99999`: `x`)"))


class SshHardening(unittest.TestCase):
    def setUp(self):
        self.s = read("host/10-root-bootstrap.sh")

    def test_sshd_policy(self):
        for line in ("PubkeyAuthentication yes", "PasswordAuthentication no",
                     "KbdInteractiveAuthentication no", "PermitRootLogin $root_login",
                     "AllowUsers $allow", "AllowTcpForwarding local", "X11Forwarding no"):
            self.assertRegex(self.s, rf"(?m)^{re.escape(line)}$", line)

    def test_no_weaker_sshd_values(self):
        for bad in ("PasswordAuthentication yes", "PermitRootLogin yes", "AllowTcpForwarding yes",
                    "PermitEmptyPasswords yes"):
            self.assertNotIn(bad, self.s)

    def test_lock_mode_leaves_only_the_dev_user_and_no_root(self):
        self.assertRegex(self.s, r'--lock-ssh.*\n(?:.*\n){1,8}.*write_sshd "\$DEV_USER" no')
        # Before the lock, root is key-only.
        self.assertIn('write_sshd "$DEV_USER root" prohibit-password', self.s)

    def test_sshd_config_is_validated_and_rolled_back(self):
        self.assertIn("/usr/sbin/sshd -t", self.s)
        self.assertIn("previous configuration restored", self.s)

    def test_authorized_keys_permissions(self):
        self.assertIn('install -d -m 700 -o "$DEV_USER" -g "$DEV_USER" "$DEV_HOME/.ssh"', self.s)
        self.assertIn('chmod 600 "$AUTH_KEYS"', self.s)

    def test_fail2ban_on_sshd(self):
        self.assertRegex(self.s, r"\[sshd\]\nenabled = true")

    def test_sudo_nopasswd_is_opt_out(self):
        self.assertIn('SUDO_NOPASSWD="${SUDO_NOPASSWD:-1}"', self.s)
        self.assertIn('case "$SUDO_NOPASSWD" in 0|1)', self.s)
        self.assertIn('rm -f "$SUDOERS_FILE"', self.s)
        self.assertIn("visudo -cf", self.s)

    def test_client_key_and_host_key_handling(self):
        c = read("client/unix/setup-devbox.sh")
        self.assertIn("ssh-keygen -t ed25519", c)
        self.assertIn("-N ''", c)  # documented trade-off: no passphrase
        self.assertIn("IdentitiesOnly yes", c)
        self.assertIn("StrictHostKeyChecking=yes", c)
        self.assertIn("--lock-ssh", c)


class FirewallHardening(unittest.TestCase):
    def test_default_policy_and_tailscale_port(self):
        s = read("host/10-root-bootstrap.sh")
        self.assertIn("ufw default deny incoming", s)
        self.assertIn("ufw allow 41641/udp", s)
        self.assertIn("ufw --force enable", s)
        # The only inbound allow rules of the bootstrap: OpenSSH (until the lock) and Tailscale.
        allows = re.findall(r"(?m)^\s*ufw allow (\S+)", s)
        self.assertEqual(sorted(allows), ["41641/udp", "OpenSSH"])

    def test_lockdown_closes_public_ssh_and_opens_tailnet_only(self):
        s = read("host/30-root-lockdown.sh")
        self.assertIn("ufw allow in on tailscale0", s)
        self.assertIn("ufw --force delete allow OpenSSH", s)
        self.assertIn("A public SSH rule is still active", s)
        # It refuses to run while an SSH session does not come from the tailnet.
        self.assertIn("not from Tailscale", s)
        self.assertNotRegex(s, r"(?m)^\s*ufw allow (?!in on tailscale0)")


class ScreenAndBrowserBindings(unittest.TestCase):
    def test_vnc_is_local_and_password_protected(self):
        u = read("host/systemd/devbox-vnc.service")
        self.assertIn(" -localhost ", u)
        self.assertIn("-SecurityTypes VncAuth", u)
        self.assertIn("-PasswordFile", u)

    def test_novnc_binds_tailnet_address_or_loopback_never_wildcard(self):
        n = read("host/bin/devbox-novnc")
        self.assertIn('listen="${ip:-127.0.0.1}"', n)
        self.assertIn('"$listen:6080" 127.0.0.1:5901', n)
        self.assertIn(r"^100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])", n)  # 100.64.0.0/10
        self.assertNotIn("0.0.0.0", n)

    def test_debugging_port_only_in_cdp_mode_and_no_address_override(self):
        c = read("host/bin/devbox-chrome")
        self.assertEqual(c.count("--remote-debugging-port"), 1)
        self.assertRegex(c, r"--cdp\)\s+ARGS\+=\(--remote-debugging-port=9222\)")
        self.assertRegex(c, r"--login\) ;;")
        self.assertNotIn("remote-debugging-address", c)
        self.assertNotIn("0.0.0.0", c)

    def test_mcp_and_helper_use_loopback_for_cdp(self):
        self.assertIn("--cdp-endpoint http://127.0.0.1:9222", read("host/20-user-setup.sh"))
        b = read("host/bin/devbox-browser")
        urls = re.findall(r"http://[^/\s\"]+:9222", b)
        self.assertTrue(urls)
        self.assertEqual(set(urls), {"http://127.0.0.1:9222"})

    def test_login_service_has_no_debugging_port(self):
        self.assertIn("devbox-chrome --login", read("host/systemd/devbox-chrome-login.service"))
        self.assertIn("devbox-chrome --cdp", read("host/systemd/devbox-chrome.service"))

    def test_vnc_password_is_random_and_private(self):
        s = read("host/20-user-setup.sh")
        self.assertIn("/dev/urandom", s)
        self.assertIn('chmod 600 "$HOME/.config/devbox/vnc-password"', s)
        self.assertIn('chmod 700 "$HOME/.config/devbox" "$HOME/.config/tigervnc"', s)

    def test_nothing_binds_the_wildcard_address(self):
        # 0.0.0.0 appears in the host scripts only as the Samba "hosts deny" catch-all.
        hits = []
        for d in ("host", "client", "templates"):
            for dirpath, _, files in os.walk(os.path.join(ROOT, d)):
                for name in files:
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as f:
                        for i, line in enumerate(f, 1):
                            if "0.0.0.0" in line:
                                hits.append((os.path.relpath(path, ROOT), line.strip()))
        self.assertEqual(hits, [("host/40-file-share.sh", "hosts deny = 0.0.0.0/0")])


class FileShareHardening(unittest.TestCase):
    def setUp(self):
        self.s = read("host/40-file-share.sh")

    def test_samba_settings(self):
        for line in ("map to guest = never", "restrict anonymous = 2", "server min protocol = SMB3",
                     "server signing = mandatory", "smb encrypt = required",
                     "disable netbios = yes", "load printers = no",
                     "hosts allow = 100.64.0.0/10 127.0.0.1", "hosts deny = 0.0.0.0/0",
                     "valid users = %S", "browseable = no"):
            self.assertRegex(self.s, rf"(?m)^\s*{re.escape(line)}$", line)

    def test_no_guest_or_wide_open_share(self):
        for bad in ("guest ok = yes", "public = yes", "server min protocol = NT1",
                    "smb encrypt = off", "server signing = disabled"):
            self.assertNotIn(bad, self.s)

    def test_config_is_validated_and_original_kept(self):
        self.assertIn('testparm -s "$CONF"', self.s)
        self.assertIn('cp -a "$CONF" "$CONF.orig"', self.s)

    def test_documented_residual_risk_still_true(self):
        # The threat model says the whole home is exported, writable. Update it if this changes.
        self.assertIn("[homes]", self.s)
        self.assertIn("read only = no", self.s)


class ApiKeyGuard(unittest.TestCase):
    def test_setup_warns_on_startup_files(self):
        s = read("host/20-user-setup.sh")
        self.assertRegex(s, r"grep -qs 'ANTHROPIC_API_KEY' \"\$HOME/.bashrc\" \"\$HOME/.profile\" "
                            r"\"\$HOME/.bash_profile\" /etc/environment")
        self.assertIn('warn "ANTHROPIC_API_KEY is set in a startup file: remove it."', s)

    def test_claude_task_unsets_credentials_variables(self):
        self.assertIn("env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN", read("host/bin/claude-task"))

    def test_relay_strips_vendor_variables(self):
        r = read("host/bin/devbox-relay")
        self.assertIn('k.startswith(("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDE_SSH", "RELAY_"))', r)

    def test_no_script_sets_an_api_key(self):
        for rel in ("host/20-user-setup.sh", "host/10-root-bootstrap.sh", "host/bin/claude-task",
                    "host/bin/devbox-relay", "client/unix/setup-devbox.sh"):
            self.assertNotRegex(read(rel), r"(?m)^\s*(export\s+)?ANTHROPIC_API_KEY=", rel)


class IptablesBackend(unittest.TestCase):
    """Oracle-style hosts: the image's iptables file stays in charge and ufw is not installed."""

    def setUp(self):
        self.lib = read("host/lib/iptables-rules.sh")
        self.boot = read("host/10-root-bootstrap.sh")
        self.lock = read("host/30-root-lockdown.sh")

    def test_backend_is_detected_and_overridable(self):
        self.assertIn('case "${FW_BACKEND:-}" in', self.lib)
        self.assertIn(":InstanceServices", self.lib)
        self.assertIn('FW="$(detect_fw_backend)"', self.boot)
        self.assertIn('FW="$(detect_fw_backend)"', self.lock)

    def test_ufw_is_installed_only_in_ufw_mode(self):
        self.assertNotRegex(self.boot, r"(?m)^\s+ufw fail2ban")
        self.assertRegex(self.boot, r'if \[ "\$FW" = "ufw" \]; then\n\s+apt-get "\$\{APT_OPTS\[@\]\}" install --no-install-recommends ufw')
        self.assertIn("iptables-persistent netfilter-persistent", self.boot)

    def test_rules_are_tested_before_they_are_installed(self):
        for name, text in (("bootstrap", self.boot), ("lockdown", self.lock)):
            test = text.index("iptables-restore --test")
            install = text.index('cat "$new_rules" > "$IPT_RULES_V4"')
            self.assertLess(test, install, name)
            # The running rules are changed one rule at a time, never reloaded from the file:
            # a reload would drop the chains of fail2ban and tailscaled.
            code = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith("#"))
            self.assertNotIn("netfilter-persistent reload", code, name)
            self.assertNotRegex(code, r"iptables-restore +<", name)

    def test_original_file_is_saved_once(self):
        self.assertIn('[ -f "$IPT_RULES_V4.devbox-orig" ] || cp -a', self.boot)

    def test_rpcbind_is_masked(self):
        self.assertIn("for u in rpcbind.socket rpcbind.service", self.boot)
        self.assertIn('systemctl mask "$u"', self.boot)
        # only on an Oracle image
        self.assertLess(self.boot.index("if oracle_image; then"), self.boot.index('systemctl mask "$u"'))

    def test_lockdown_needs_the_tailnet_path_before_closing_ssh(self):
        a = self.lock.index("No tailnet ACCEPT rule is active")
        b = self.lock.index('drop_public_ssh "$new_rules"')
        self.assertLess(a, b)
        self.assertIn("has_public_ssh_rule \"$live\"", self.lock)
        self.assertIn("not from Tailscale", self.lock)

    def test_helpers_never_touch_instance_services_or_output(self):
        # Every live command the helpers run is a check, insert or delete on INPUT; no flush, no
        # policy change, no reload, and InstanceServices is only named by the detection.
        code = "\n".join(l for l in self.lib.split("\n") if not l.lstrip().startswith("#"))
        self.assertNotRegex(code, r"iptables +-[FXPZNAR]\b|iptables-restore|netfilter-persistent")
        for flag, chain in re.findall(r"\biptables +-([A-Z]) +(\S+)", code):
            self.assertIn(flag, "CIDS")
            self.assertEqual(chain, "INPUT")
        # Rules the helpers match or write: INPUT, plus FORWARD in the baseline file only.
        self.assertTrue(set(re.findall(r"-A ([A-Za-z]+)", code)) <= {"INPUT", "FORWARD"})
        self.assertNotIn("OUTPUT -", code)
        self.assertEqual([l.strip() for l in code.split("\n") if "InstanceServices" in l],
                         ["[ -f \"$IPT_RULES_V4\" ] && grep -q '^:InstanceServices' \"$IPT_RULES_V4\""])


class DailyUseHardening(unittest.TestCase):
    def test_remote_control_and_relay_unit_unset_api_credentials(self):
        for rel in ("host/systemd/devbox-rc.service", "host/systemd/devbox-relay.service"):
            self.assertRegex(read(rel), r"(?m)^UnsetEnvironment=ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN$", rel)

    def test_share_hides_secret_dot_folders(self):
        s = read("host/40-file-share.sh")
        self.assertRegex(s, r"(?m)^\s*veto files = /\.ssh/\.gnupg/\.config/\.local/\.claude/\.claude\.json/\.oci/\.aws/\.netrc/\.git-credentials/\.npmrc/\.docker/\.kube/$")
        self.assertRegex(s, r"(?m)^\s*delete veto files = no$")

    def test_browser_status_checks_the_running_vnc_server(self):
        b = read("host/bin/devbox-browser")
        self.assertIn('pgrep -u "$(id -u)" -x Xtigervnc', b)
        self.assertIn('ps -p "$pid" -o args=', b)
        self.assertIn("VNC password: on", b)
        self.assertIn("VNC password: OFF", b)
        self.assertIn("vnc_password_line\n", b)

    def test_notif_topic_is_a_private_file_and_never_in_the_command_line(self):
        n = read("host/bin/notif")
        self.assertIn("devbox/ntfy-topic", n)
        self.assertIn("chmod 600", n)
        self.assertIn("--max-time 15", n)

    def test_claude_task_passes_the_instruction_through_a_file(self):
        t = read("host/bin/claude-task")
        self.assertIn('printf \'%s\' "$prompt" > "$pfile"', t)
        self.assertIn('chmod 700 "$pdir"', t)


class RelayGuards(unittest.TestCase):
    def setUp(self):
        self.r = read("host/bin/devbox-relay")

    def test_thresholds(self):
        self.assertIn('ABSENCE_MIN = float(os.environ.get("RELAY_ABSENCE_MIN", "10"))', self.r)
        self.assertIn("MAX_AGE_H = 24", self.r)
        self.assertIn("MAX_ATTEMPTS = 3", self.r)

    def test_only_desktop_sessions_and_never_a_copy(self):
        self.assertIn('head_entrypoint(path) != "claude-desktop"', self.r)
        self.assertIn("a relayed copy is never relayed in turn", self.r)

    def test_launch_command_is_a_forked_background_copy(self):
        self.assertIn('"--resume", sid, "--fork-session", "--bg"', self.r)
        self.assertIn('"--permission-mode", "auto"', self.r)

    def test_stops_and_dry_run(self):
        self.assertIn('DRY = os.environ.get("RELAY_DRY_RUN") == "1"', self.r)
        self.assertIn("a deliberate stop", self.r)  # Escape is respected

    def test_service_does_not_kill_relayed_copies_on_restart(self):
        self.assertIn("KillMode=process", read("host/systemd/devbox-relay.service"))


if __name__ == "__main__":
    unittest.main()
