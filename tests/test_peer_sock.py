"""Unit tests for host/bin/peer-sock (stdlib only, Linux: it reads /proc).

The registry is a temporary directory set through CLAUDE_CONFIG_DIR. Live entries use this test's
own pid and start time, with a real listening Unix socket; nothing reads the real ~/.claude.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "host", "bin", "peer-sock")


def load():
    loader = importlib.machinery.SourceFileLoader("peer_sock", PATH)
    spec = importlib.util.spec_from_loader("peer_sock", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


ps = load()


@unittest.skipUnless(os.path.exists("/proc/self/stat"), "needs /proc")
class PeerSock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="peer-sock-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        os.mkdir(os.path.join(self.tmp, "sessions"))
        self.env = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.tmp})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.pid = os.getpid()
        self.start = ps.proc_start(self.pid)
        self.socks = []

    def sock(self, name):
        path = os.path.join(self.tmp, name + ".sock")
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(path)
        s.listen(1)
        self.addCleanup(s.close)
        return path

    def entry(self, fname, **fields):
        d = {"pid": self.pid, "procStart": self.start, "kind": "interactive"}
        d.update(fields)
        with open(os.path.join(self.tmp, "sessions", fname), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ps.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_live_entry_is_listed_with_its_uds_address(self):
        path = self.sock("a")
        self.entry("1.json", name="Lead session", sessionId="1111-aaaa", hostSessionId="local_aaaa-1",
                   messagingSocketPath=path)
        rows = ps.live_sessions()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["to"], "uds:" + path)
        self.assertEqual(rows[0]["desktop_id"], "local_aaaa-1")

    def test_dead_or_incomplete_entries_are_skipped(self):
        live = self.sock("live")
        self.entry("ok.json", name="ok", messagingSocketPath=live)
        self.entry("nosock.json", name="no socket file", messagingSocketPath=os.path.join(self.tmp, "gone.sock"))
        self.entry("nokey.json", name="no socket key")
        self.entry("reused.json", name="pid reused", messagingSocketPath=live, procStart="1")
        self.entry("deadpid.json", name="dead pid", messagingSocketPath=live, pid=2 ** 22 + 7)
        with open(os.path.join(self.tmp, "sessions", "broken.json"), "w", encoding="utf-8") as f:
            f.write("{not json")
        self.entry("list.json")  # overwritten below with a JSON list
        with open(os.path.join(self.tmp, "sessions", "list.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        self.assertEqual([r["name"] for r in ps.live_sessions()], ["ok"])

    def test_match_by_desktop_id_session_id_title_and_pid(self):
        a, b = self.sock("a"), self.sock("b")
        self.entry("1.json", name="Engine fidelity", sessionId="bd80c037-4051", hostSessionId="local_3804874d-cd5b",
                   messagingSocketPath=a)
        self.entry("2.json", name="Wizard optimisation", sessionId="762ffa52-9d1d", hostSessionId="local_2465b9aa-9fa0",
                   messagingSocketPath=b)
        rows = ps.live_sessions()
        self.assertEqual([r["to"] for r in ps.match(rows, "local_3804874d-cd5b")], ["uds:" + a])
        self.assertEqual([r["to"] for r in ps.match(rows, "762ffa52-9d1d")], ["uds:" + b])
        self.assertEqual([r["to"] for r in ps.match(rows, "wizard")], ["uds:" + b])
        self.assertEqual([r["to"] for r in ps.match(rows, "762ffa")], ["uds:" + b])
        self.assertEqual(ps.match(rows, "wi"), [])  # too short for a substring match
        self.assertEqual(len(ps.match(rows, str(self.pid))), 2)

    def test_exact_title_wins_over_substring(self):
        a, b = self.sock("a"), self.sock("b")
        self.entry("1.json", name="Audit", messagingSocketPath=a)
        self.entry("2.json", name="Audit of the builds", messagingSocketPath=b)
        self.assertEqual([r["to"] for r in ps.match(ps.live_sessions(), "audit")], ["uds:" + a])

    def test_exit_codes_and_output(self):
        a, b = self.sock("a"), self.sock("b")
        self.entry("1.json", name="Report writer", hostSessionId="local_x1", messagingSocketPath=a)
        self.entry("2.json", name="Report reviewer", hostSessionId="local_x2", messagingSocketPath=b)
        code, out, _ = self.run_main("writer")
        self.assertEqual(code, 0)
        self.assertEqual(out, f"uds:{a}\tReport writer\tlocal_x1\n")
        code, out, err = self.run_main("report")
        self.assertEqual((code, out.count("\n")), (3, 2))
        self.assertIn("several sessions match", err)
        code, out, err = self.run_main("nobody here")
        self.assertEqual((code, out), (2, ""))
        code, out, _ = self.run_main("-a", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 2)
        code, _, err = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("Usage", err)


if __name__ == "__main__":
    unittest.main()
