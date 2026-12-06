"""Tests of host/lib/iptables-rules.sh, the text helpers for hosts that use /etc/iptables/rules.v4.

The helpers run through bash on temporary copies of tests/fixtures/oracle-rules.v4 (the real file of
an Oracle Ubuntu 24.04 aarch64 image). Nothing needs root and nothing touches the system.

Run: python3 -B -m unittest discover -s tests
"""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "host", "lib", "iptables-rules.sh")
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "oracle-rules.v4")

TAILNET = "-A INPUT -i tailscale0 -m comment --comment devbox-tailnet -j ACCEPT"
DIRECT = "-A INPUT -p udp -m udp --dport 41641 -m comment --comment devbox-tailscale-direct -j ACCEPT"
SSH = "-A INPUT -p tcp -m state --state NEW -m tcp --dport 22 -j ACCEPT"
REJECT = "-A INPUT -j REJECT --reject-with icmp-host-prohibited"


def call(func, path, **env):
    """Run one helper on `path`; return (exit status, stdout)."""
    e = dict(os.environ, **env)
    p = subprocess.run(["bash", "-c", f'. "{LIB}"; {func} "$1"', "bash", path],
                       capture_output=True, text=True, env=e)
    return p.returncode, p.stdout


class IptablesHelpers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.path = os.path.join(self.tmp, "rules.v4")
        shutil.copy(FIXTURE, self.path)
        with open(FIXTURE, encoding="utf-8") as f:
            self.original = f.read().split("\n")

    def lines(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read().split("\n")

    def test_fixture_is_the_oracle_image_file(self):
        self.assertIn(":InstanceServices - [0:0]", self.original)
        self.assertIn(SSH, self.original)
        self.assertEqual(call("has_tailnet_rule", self.path)[0], 1)

    def test_rules_are_inserted_once_before_the_reject(self):
        self.assertEqual(call("add_tailnet_rules", self.path)[0], 0)
        out = self.lines()
        self.assertEqual(out.count(TAILNET), 1)
        self.assertEqual(out.count(DIRECT), 1)
        reject = out.index(REJECT)
        self.assertEqual(out.index(TAILNET), reject - 2)
        self.assertEqual(out.index(DIRECT), reject - 1)
        # Only those two lines are new.
        self.assertEqual([l for l in out if l not in self.original], [TAILNET, DIRECT])

    def test_second_run_changes_nothing(self):
        call("add_tailnet_rules", self.path)
        once = self.lines()
        self.assertEqual(call("add_tailnet_rules", self.path)[0], 0)
        self.assertEqual(self.lines(), once)

    def test_one_missing_rule_is_added_alone(self):
        call("add_tailnet_rules", self.path)
        out = [l for l in self.lines() if l != DIRECT]
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
        call("add_tailnet_rules", self.path)
        out = self.lines()
        self.assertEqual(out.count(TAILNET), 1)
        self.assertEqual(out.count(DIRECT), 1)
        self.assertLess(out.index(DIRECT), out.index(REJECT))

    def test_instance_services_lines_are_untouched_byte_for_byte(self):
        call("add_tailnet_rules", self.path)
        call("drop_public_ssh", self.path)

        def keep(lines):
            return [l for l in lines if "InstanceServices" in l or " OUTPUT " in l or l.startswith(":")]
        self.assertEqual(keep(self.lines()), keep(self.original))
        self.assertGreater(len(keep(self.original)), 10)

    def write(self, lines):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_an_open_input_chain_is_refused_and_left_unchanged(self):
        # No final REJECT: adding ACCEPT rules would hide that the host has no firewall.
        no_reject = [l for l in self.original if l != REJECT]
        self.write(no_reject)
        before = self.lines()
        self.assertNotEqual(call("add_tailnet_rules", self.path)[0], 0)
        self.assertEqual(self.lines(), before)
        self.assertEqual(call("input_closed", self.path)[0], 1)

    def test_a_drop_policy_or_final_drop_counts_as_closed(self):
        self.assertEqual(call("input_closed", self.path)[0], 0)
        self.write(["*filter", ":INPUT DROP [0:0]", "COMMIT"])
        self.assertEqual(call("input_closed", self.path)[0], 0)
        self.write(["*filter", ":INPUT ACCEPT [0:0]", "-A INPUT -i lo -j ACCEPT", "-A INPUT -j DROP", "COMMIT"])
        self.assertEqual(call("input_closed", self.path)[0], 0)
        self.assertEqual(call("add_tailnet_rules", self.path)[0], 0)
        out = self.lines()
        self.assertLess(out.index(TAILNET), out.index("-A INPUT -j DROP"))
        # A conditional reject does not close the chain.
        self.write(["*filter", ":INPUT ACCEPT [0:0]", "-A INPUT -p tcp -j REJECT", "COMMIT"])
        self.assertEqual(call("input_closed", self.path)[0], 1)

    def test_rules_go_into_the_filter_table_only(self):
        nat = ["*nat", ":PREROUTING ACCEPT [0:0]", ":INPUT ACCEPT [0:0]", "COMMIT"]
        self.write(nat + self.original)
        self.assertEqual(call("add_tailnet_rules", self.path)[0], 0)
        out = self.lines()
        filter_start = out.index("*filter")
        self.assertGreater(out.index(TAILNET), filter_start)
        self.assertEqual(out[:len(nat)], nat)

    def test_a_file_without_a_filter_table_is_refused(self):
        self.write(["*nat", ":PREROUTING ACCEPT [0:0]", "COMMIT"])
        self.assertNotEqual(call("add_tailnet_rules", self.path)[0], 0)

    def test_a_multiport_ssh_rule_is_refused_and_left_unchanged(self):
        i = self.original.index(SSH)
        self.write(self.original[:i] + ["-A INPUT -p tcp -m multiport --dports 22,80 -j ACCEPT"] + self.original[i:])
        before = self.lines()
        self.assertEqual(call("drop_public_ssh", self.path)[0], 2)
        self.assertEqual(self.lines(), before)

    def test_drop_public_ssh_removes_only_the_tcp_22_line(self):
        call("add_tailnet_rules", self.path)
        before = self.lines()
        self.assertEqual(call("drop_public_ssh", self.path)[0], 0)
        after = self.lines()
        self.assertEqual([l for l in before if l not in after], [SSH])
        self.assertEqual(len(after), len(before) - 1)

    def test_drop_public_ssh_keeps_loopback_and_tailnet_rules_on_22(self):
        extra = ["-A INPUT -i tailscale0 -p tcp -m tcp --dport 22 -j ACCEPT",
                 "-A INPUT -i lo -p tcp -m tcp --dport 22 -j ACCEPT"]
        i = self.original.index(SSH)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.original[:i] + extra + [SSH] + self.original[i + 1:]))
        call("drop_public_ssh", self.path)
        out = self.lines()
        for line in extra:
            self.assertIn(line, out)
        self.assertNotIn(SSH, out)

    def test_has_tailnet_rule(self):
        self.assertEqual(call("has_tailnet_rule", self.path)[0], 1)
        call("add_tailnet_rules", self.path)
        self.assertEqual(call("has_tailnet_rule", self.path)[0], 0)

    def test_has_public_ssh_rule(self):
        self.assertEqual(call("has_public_ssh_rule", self.path)[0], 0)
        call("drop_public_ssh", self.path)
        self.assertEqual(call("has_public_ssh_rule", self.path)[0], 1)
        # iptables -S style, multiport.
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("-A INPUT -p tcp -m multiport --dports 22,80 -j ACCEPT\n")
        self.assertEqual(call("has_public_ssh_rule", self.path)[0], 0)

    def test_file_mode_is_preserved(self):
        os.chmod(self.path, 0o640)
        call("add_tailnet_rules", self.path)
        call("drop_public_ssh", self.path)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o640)

    def test_missing_file_is_an_error(self):
        missing = os.path.join(self.tmp, "nope")
        self.assertNotEqual(call("add_tailnet_rules", missing)[0], 0)
        self.assertNotEqual(call("drop_public_ssh", missing)[0], 0)

    def test_backend_detection(self):
        missing = os.path.join(self.tmp, "no-fw-file")
        env = dict(IPT_RULES_V4=self.path, DEVBOX_FW_FILE=missing)
        rc, out = call("detect_fw_backend", self.path, **env)
        self.assertEqual((rc, out.strip()), (0, "iptables"))   # Oracle image
        plain = os.path.join(self.tmp, "plain")
        with open(plain, "w", encoding="utf-8") as f:
            f.write("*filter\n:INPUT ACCEPT [0:0]\nCOMMIT\n")
        env = dict(IPT_RULES_V4=plain, DEVBOX_FW_FILE=missing)
        # Any other host: ufw, whatever packages are installed (the bootstrap asks before
        # replacing an existing iptables-persistent setup).
        self.assertEqual(call("detect_fw_backend", plain, **env)[1].strip(), "ufw")
        for forced in ("ufw", "iptables"):
            rc, out = call("detect_fw_backend", plain, FW_BACKEND=forced, **env)
            self.assertEqual((rc, out.strip()), (0, forced))
        rc, _ = call("detect_fw_backend", plain, FW_BACKEND="nft", **env)
        self.assertNotEqual(rc, 0)

    def test_the_recorded_backend_wins_over_detection(self):
        recorded = os.path.join(self.tmp, "fw-backend")
        with open(recorded, "w", encoding="utf-8") as f:
            f.write("ufw\n")
        # Oracle image bootstrapped with FW_BACKEND=ufw: the lockdown must keep ufw.
        rc, out = call("detect_fw_backend", self.path, IPT_RULES_V4=self.path, DEVBOX_FW_FILE=recorded)
        self.assertEqual(out.strip(), "ufw")
        rc, out = call("detect_fw_backend", self.path, IPT_RULES_V4=self.path, DEVBOX_FW_FILE=recorded,
                       FW_BACKEND="iptables")
        self.assertEqual(out.strip(), "iptables")

if __name__ == "__main__":
    unittest.main()
