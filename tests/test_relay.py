"""Unit tests for host/bin/devbox-relay (stdlib only).

The relay has no .py extension, so it is loaded with SourceFileLoader. Every module-level
path is redirected to a temporary directory: nothing here touches the real ~/.config,
~/.claude or ~/dev/_relay, and no `claude` binary is ever run.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RELAY_PATH = os.path.join(ROOT, "host", "bin", "devbox-relay")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

SID = "11111111-2222-3333-4444-555555555555"
SID2 = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
FORK = "ffffffff-0000-1111-2222-333333333333"


def load_relay():
    """Import the daemon with a neutral environment (no RELAY_* variables, tmp HOME)."""
    home = tempfile.mkdtemp(prefix="relay-import-")
    env = {k: v for k, v in os.environ.items() if not k.startswith("RELAY_")}
    env["HOME"] = home
    try:
        with mock.patch.dict(os.environ, env, clear=True):
            loader = importlib.machinery.SourceFileLoader("devbox_relay", RELAY_PATH)
            spec = importlib.util.spec_from_loader("devbox_relay", loader)
            mod = importlib.util.module_from_spec(spec)
            loader.exec_module(mod)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    return mod


relay = load_relay()
T0 = relay.parse_ts("2026-11-09T08:00:00.000Z")


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return relay.analyze(relay._iter_json(f))


class RelayCase(unittest.TestCase):
    """Redirects every path of the module into a fresh tmp HOME."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="relay-test-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.projects = os.path.join(self.home, ".claude", "projects")
        os.makedirs(os.path.join(self.projects, "proj"))
        for name, value in {
            "HOME": self.home,
            "STATE_DIR": os.path.join(self.home, "state"),
            "LOG_FILE": os.path.join(self.home, "relay", "log.md"),
            "PROJECTS": self.projects,
            "CLAUDE": "/nonexistent/claude",
            "DRY": False,
            "FORCE_ABSENT": False,
            "TEST_IDS": set(),
        }.items():
            patcher = mock.patch.object(relay, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.logs = []
        patcher = mock.patch.object(relay, "log", self.logs.append)
        patcher.start()
        self.addCleanup(patcher.stop)
        relay._CACHE.clear()
        self.addCleanup(relay._CACHE.clear)

    def put_transcript(self, fixture_name, sid=SID, mtime=T0):
        dst = os.path.join(self.projects, "proj", sid + ".jsonl")
        shutil.copy(os.path.join(FIXTURES, fixture_name), dst)
        os.utime(dst, (mtime, mtime))
        return dst


class ParseTs(unittest.TestCase):
    def test_z_suffix_and_offset_agree(self):
        self.assertEqual(relay.parse_ts("2026-11-09T08:00:00Z"),
                         relay.parse_ts("2026-11-09T09:00:00+01:00"))

    def test_milliseconds(self):
        self.assertEqual(relay.parse_ts("2026-11-09T08:00:00.500Z") - T0, 0.5)

    def test_epoch_value(self):
        self.assertEqual(relay.parse_ts("1970-01-01T00:00:01Z"), 1.0)

    def test_invalid_values_give_none(self):
        for bad in (None, "", "yesterday", "2026-13-45T00:00:00Z", 12345, [], {}, b"2026-11-09"):
            with self.subTest(value=bad):
                self.assertIsNone(relay.parse_ts(bad))


class Analyze(RelayCase):
    def test_finished_turn(self):
        st = fixture("finished.jsonl")
        self.assertTrue(st["finished"])
        self.assertFalse(st["pending_tool"])
        self.assertFalse(st["auth_error"])
        self.assertEqual(st["entrypoint"], "claude-desktop")
        self.assertEqual(st["cwd"], "/home/user/dev/app")
        self.assertEqual(st["model"], "claude-opus-5-5")
        self.assertEqual(st["name"], "Fix the build")
        self.assertEqual(st["last_ts"], T0 + 60)

    def test_pending_tool(self):
        st = fixture("pending_tool.jsonl")
        self.assertTrue(st["pending_tool"])
        self.assertFalse(st["finished"])

    def test_interrupted_with_escape_is_a_finished_turn(self):
        st = fixture("interrupted.jsonl")
        self.assertTrue(st["finished"])
        self.assertTrue(st["pending_tool"])   # the tool_use never got a result

    def test_401_series_without_recovery(self):
        st = fixture("auth_series.jsonl")
        self.assertEqual(st["trailing_auth_ts"], T0 + 5 * 60)   # the latest retry
        self.assertFalse(st["auth_error"])
        self.assertEqual(st["last_ts"], T0 + 2 * 60)            # retries are not conversation

    def test_401_series_then_recovery_clears_trailing_error(self):
        st = fixture("auth_recovered.jsonl")
        self.assertIsNone(st["trailing_auth_ts"])
        self.assertTrue(st["finished"])

    def test_malformed_lines_are_skipped(self):
        st = fixture("malformed.jsonl")
        self.assertEqual(st["entrypoint"], "claude-desktop")
        self.assertTrue(st["finished"])
        self.assertEqual(st["last_ts"], T0 + 60)

    def test_synthetic_model_never_recorded_and_api_error_detected(self):
        st = fixture("synthetic_model.jsonl")
        self.assertEqual(st["model"], "claude-opus-5-5")
        self.assertTrue(st["auth_error"])
        self.assertFalse(st["finished"])

    def test_non_auth_api_error_is_not_auth(self):
        recs = [
            {"type": "user", "timestamp": "2026-11-09T08:00:00Z",
             "message": {"role": "user", "content": "x"}},
            {"type": "assistant", "timestamp": "2026-11-09T08:01:00Z", "isApiErrorMessage": True,
             "message": {"role": "assistant", "model": "<synthetic>",
                         "content": [{"type": "text", "text": "API Error: 529 overloaded"}]}},
        ]
        st = relay.analyze(recs)
        self.assertFalse(st["auth_error"])
        self.assertIsNone(st["model"])

    def test_sidechain_records_are_ignored(self):
        st = fixture("sidechain.jsonl")
        self.assertFalse(st["pending_tool"])
        self.assertTrue(st["finished"])

    def test_empty_conversation_defaults(self):
        st = relay.analyze([])
        self.assertTrue(st["finished"])
        self.assertIsNone(st["last_ts"])
        self.assertFalse(st["pending_tool"])

    def test_assistant_stop_reason_tool_use_without_open_tool_is_not_finished(self):
        recs = [{"type": "assistant", "timestamp": "2026-11-09T08:00:00Z",
                 "message": {"role": "assistant", "stop_reason": "max_tokens",
                             "content": [{"type": "text", "text": "cut"}]}}]
        self.assertFalse(relay.analyze(recs)["finished"])

    def test_analyze_file_reads_and_caches(self):
        path = self.put_transcript("finished.jsonl")
        first = relay.analyze_file(path)
        self.assertIs(relay.analyze_file(path), first)   # same (path, size, mtime): cached
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "timestamp": "2026-11-09T09:00:00Z",
                                "message": {"role": "assistant", "stop_reason": "tool_use",
                                            "content": [{"type": "tool_use", "id": "z"}]}}) + "\n")
        second = relay.analyze_file(path)
        self.assertIsNot(second, first)
        self.assertTrue(second["pending_tool"])
        self.assertEqual(len([k for k in relay._CACHE if k[0] == path]), 1)

    def test_analyze_file_missing_file(self):
        self.assertIsNone(relay.analyze_file(os.path.join(self.home, "nope.jsonl")))


def mk(**over):
    st = {"entrypoint": "claude-desktop", "model": "m", "cwd": "/", "name": None,
          "last_ts": 1_000_000.0, "auth_error": False, "trailing_auth_ts": None,
          "pending_tool": False, "finished": True}
    st.update(over)
    return st


class Decide(RelayCase):
    BUSY = {"pid": 1, "status": "busy"}
    WAITING = {"pid": 1, "status": "waiting"}

    def check(self, expected, st, agent, t, activity=None, absent_since=None):
        self.assertEqual(relay.decide(st, agent, t, activity, absent_since), expected)

    def test_table(self):
        L = 1_000_000.0
        cases = [
            # (label, state, agent, t, activity, absent_since, expected)
            ("finished, no process", mk(), None, L + 60, None, None, None),
            ("unfinished, no process", mk(finished=False), None, L + 60, None, None, "dead"),
            ("unfinished, busy process", mk(finished=False), self.BUSY, L + 60, None, None, None),
            ("auth error wins even with a live process", mk(auth_error=True), self.BUSY, L + 60, None, None, "auth"),
            ("auth error, no process", mk(auth_error=True), None, L + 60, None, None, "auth"),
            ("waiting and idle", mk(finished=False), self.WAITING, L + 3600, L, None, "waiting"),
            ("no timestamp at all", mk(last_ts=None), None, L, None, None, None),
            ("activity alone gives a reference", mk(last_ts=None, finished=False), None, L + 60, L, None, "dead"),
        ]
        for label, st, agent, t, activity, since, expected in cases:
            with self.subTest(label):
                self.check(expected, st, agent, t, activity, since)

    def test_max_age_boundary(self):
        L = 1_000_000.0
        day = relay.MAX_AGE_H * 3600
        st = mk(finished=False)
        self.check("dead", st, None, L + day)
        self.check(None, st, None, L + day + 1)

    def test_max_age_uses_the_most_recent_of_timestamp_and_activity(self):
        L = 1_000_000.0
        day = relay.MAX_AGE_H * 3600
        self.check("dead", mk(finished=False), None, L + day + 1, activity=L + 10)

    def test_margin_boundary(self):
        L = 1_000_000.0
        st = mk(finished=False)
        since = L + relay.MARGIN_S
        self.check("dead", st, None, L + 3600, absent_since=since)          # ref == since - margin
        self.check(None, st, None, L + 3600, absent_since=since + 1)        # one second too early

    def test_margin_ignored_without_absence_reference(self):
        self.check("dead", mk(finished=False), None, 1_000_000.0 + 3600, absent_since=None)

    def test_trailing_auth_boundary(self):
        L = 1_000_000.0
        st = mk(trailing_auth_ts=L + 100)
        self.check(None, st, self.BUSY, L + 100 + 300)
        self.check("auth", st, self.BUSY, L + 100 + 301)

    def test_trailing_auth_takes_precedence_over_finished_no_process(self):
        L = 1_000_000.0
        self.check("auth", mk(trailing_auth_ts=L), None, L + 400)

    def test_waiting_boundary(self):
        L = 1_000_000.0
        st = mk(finished=False)
        wait = relay.WAIT_MIN * 60
        self.check(None, st, self.WAITING, L + wait - 1, activity=L)       # still "recent"
        self.check("waiting", st, self.WAITING, L + wait, activity=L)      # exactly WAIT_MIN idle
        self.check("waiting", st, self.WAITING, L + wait + 1, activity=L)

    def test_waiting_without_activity_info_counts_as_idle(self):
        L = 1_000_000.0
        self.check("waiting", mk(), self.WAITING, L + 60, activity=None)

    def test_busy_process_is_never_relayed_for_waiting(self):
        L = 1_000_000.0
        self.check(None, mk(finished=False), self.BUSY, L + 10_000, activity=L)

    def test_fixtures_end_to_end(self):
        t = T0 + 3600
        left = T0 + 300
        cases = [
            ("finished.jsonl", self.BUSY, None),
            ("finished.jsonl", None, None),
            ("pending_tool.jsonl", None, "dead"),
            ("pending_tool.jsonl", self.BUSY, None),
            ("interrupted.jsonl", None, None),
            ("synthetic_model.jsonl", self.BUSY, "auth"),
            ("auth_series.jsonl", self.BUSY, "auth"),
            ("auth_recovered.jsonl", self.BUSY, None),
        ]
        for name, agent, expected in cases:
            with self.subTest(name=name, agent=agent):
                self.check(expected, fixture(name), agent, t, None, left)


class Helpers(RelayCase):
    def test_descendants_walks_the_whole_tree(self):
        cmap = {1: [2, 3], 2: [4], 4: [5], 9: [10]}
        self.assertEqual(sorted(relay.descendants(1, cmap)), [2, 3, 4, 5])
        self.assertEqual(relay.descendants(5, cmap), [])
        self.assertEqual(relay.descendants(77, cmap), [])

    def test_children_map_parses_stat_with_odd_command_names(self):
        stats = {
            "/proc/100/stat": "100 (weird) name) S 1 100 100 0",
            "/proc/101/stat": "101 (child) S 100 100 100 0",
            "/proc/102/stat": "garbage",
        }
        real_open = open

        def fake_open(path, *a, **kw):
            if path in stats:
                return io.StringIO(stats[path])
            if str(path).startswith("/proc/103/"):
                raise OSError("gone")
            return real_open(path, *a, **kw)

        with mock.patch.object(relay, "all_pids", return_value=[100, 101, 102, 103]), \
                mock.patch("builtins.open", fake_open):
            cmap = relay.children_map()
        self.assertEqual(cmap, {1: [100], 100: [101]})

    @unittest.skipUnless(os.path.isdir("/proc/self"), "needs /proc")
    def test_children_map_sees_a_real_child_process(self):
        import subprocess
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertIn(child.pid, relay.children_map().get(os.getpid(), []))
            self.assertIn(child.pid, relay.descendants(os.getpid(), relay.children_map()))
        finally:
            child.kill()
            child.wait()

    def test_pid_alive(self):
        self.assertTrue(relay.pid_alive(os.getpid()))
        self.assertFalse(relay.pid_alive("not a pid"))
        self.assertFalse(relay.pid_alive(None))

    def test_text_of(self):
        self.assertEqual(relay.text_of({"content": "plain"}), "plain")
        self.assertEqual(relay.text_of({"content": [{"type": "text", "text": "a"},
                                                    {"type": "tool_use"}, "x",
                                                    {"type": "text", "text": "b"}]}), "a b")
        self.assertEqual(relay.text_of(None), "")
        self.assertEqual(relay.text_of({"content": 5}), "")

    def test_head_entrypoint_only_reads_the_first_lines(self):
        path = os.path.join(self.home, "t.jsonl")
        with open(path, "w") as f:
            f.write('{"entrypoint": "claude-desktop"}\n')
        self.assertEqual(relay.head_entrypoint(path), "claude-desktop")
        with open(path, "w") as f:
            f.write("{}\n" * 40 + '{"entrypoint": "cli"}\n')
        self.assertIsNone(relay.head_entrypoint(path))
        self.assertIsNone(relay.head_entrypoint(os.path.join(self.home, "missing")))

    def test_last_activity_includes_subagent_transcripts(self):
        path = self.put_transcript("finished.jsonl", mtime=T0)
        sub = os.path.join(path[:-6], "subagents")
        os.makedirs(sub)
        sub_file = os.path.join(sub, "agent-1.jsonl")
        open(sub_file, "w").close()
        os.utime(sub_file, (T0 + 500, T0 + 500))
        self.assertEqual(relay.last_activity(path), T0 + 500)

    def test_agents_none_on_cli_failure(self):
        def run(rc, out="", exc=None):
            if exc:
                return mock.patch.object(relay.subprocess, "run", side_effect=exc)
            return mock.patch.object(relay.subprocess, "run",
                                     return_value=mock.Mock(returncode=rc, stdout=out))
        with run(1, "[]"):
            self.assertIsNone(relay.agents())
        with run(0, ""):
            self.assertIsNone(relay.agents())
        with run(0, "not json"):
            self.assertIsNone(relay.agents())
        with run(0, '{"sessionId": "x"}'):
            self.assertIsNone(relay.agents())
        with run(0, exc=OSError("no claude")):
            self.assertIsNone(relay.agents())
        with run(0, exc=relay.subprocess.TimeoutExpired("claude", 60)):
            self.assertIsNone(relay.agents())
        with run(0, json.dumps([{"sessionId": SID, "name": "a"}, {"name": "no id"}, "junk"])):
            self.assertEqual(relay.agents(), {SID: {"sessionId": SID, "name": "a"}})


class StateAndHandled(RelayCase):
    def test_save_load_roundtrip_and_defaults(self):
        self.assertEqual(relay.load("x.json", "dflt"), "dflt")
        relay.save("x.json", {"é": 1})
        self.assertEqual(relay.load("x.json", None), {"é": 1})
        self.assertFalse(os.path.exists(os.path.join(relay.STATE_DIR, "x.json.tmp")))

    def test_load_corrupt_file_gives_default(self):
        os.makedirs(relay.STATE_DIR)
        with open(os.path.join(relay.STATE_DIR, "bad.json"), "w") as f:
            f.write("{oops")
        self.assertEqual(relay.load("bad.json", 7), 7)

    def test_already_handled_table(self):
        st = mk(last_ts=1000.0)
        cases = [
            ("no record", None, False),
            ("launched, conversation unchanged", {"state": "launched", "last_ts": 1000.0}, True),
            ("launched, original moved on by exactly 60 s", {"state": "launched", "last_ts": 940.0}, True),
            ("launched, original moved on by 61 s", {"state": "launched", "last_ts": 939.0}, False),
            ("launched, record without last_ts", {"state": "launched"}, True),
            ("failed, first attempt", {"state": "failed", "attempts": 1}, False),
            ("failed, attempts below max", {"state": "failed", "attempts": relay.MAX_ATTEMPTS - 1}, False),
            ("failed, max attempts", {"state": "failed", "attempts": relay.MAX_ATTEMPTS}, True),
            ("failed, attempts missing counts as 1", {"state": "failed"}, False),
        ]
        for label, rec, expected in cases:
            with self.subTest(label):
                if os.path.isdir(relay.STATE_DIR):
                    shutil.rmtree(relay.STATE_DIR)
                if rec is not None:
                    relay.save(SID + ".json", rec)
                self.assertEqual(relay.already_handled(SID, st), expected)

    def test_already_handled_without_conversation_timestamp(self):
        relay.save(SID + ".json", {"state": "launched", "last_ts": 5.0})
        self.assertTrue(relay.already_handled(SID, mk(last_ts=None)))

    def test_pin_job_adds_once_and_survives_garbage(self):
        pins = os.path.join(self.home, ".claude", "jobs", "pins.json")
        relay.pin_job("abc123")
        relay.pin_job("abc123")
        relay.pin_job("def456")
        relay.pin_job(None)
        with open(pins) as f:
            self.assertEqual(json.load(f), ["abc123", "def456"])
        with open(pins, "w") as f:
            f.write('{"not": "a list"}')
        relay.pin_job("zzz999")
        with open(pins) as f:
            self.assertEqual(json.load(f), ["zzz999"])


class LastReply(RelayCase):
    def write_fork(self, lines):
        path = os.path.join(self.projects, "proj", FORK + ".jsonl")
        with open(path, "w", encoding="utf-8") as f:
            for line in lines:
                f.write(line if isinstance(line, str) else json.dumps(line))
                f.write("\n")

    @staticmethod
    def reply(text, ts="2026-11-09T08:05:00Z", **kw):
        r = {"type": "assistant", "timestamp": ts,
             "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}
        r.update(kw)
        return r

    def test_rejects_bad_ids_and_missing_transcripts(self):
        self.assertIsNone(relay.last_reply(None))
        self.assertIsNone(relay.last_reply("../../etc/passwd"))
        self.assertIsNone(relay.last_reply(FORK))   # valid id, no transcript

    def test_returns_latest_text_reply_and_skips_errors_and_tool_only(self):
        self.write_fork([
            self.reply("first"),
            self.reply("final   answer\nwith  spaces", ts="2026-11-09T08:10:00Z"),
            {"type": "assistant", "timestamp": "2026-11-09T08:11:00Z",
             "message": {"content": [{"type": "tool_use", "id": "x"}]}},
            self.reply("API Error 401", isApiErrorMessage=True),
            "garbage line",
        ])
        when, text = relay.last_reply(FORK)
        self.assertEqual(text, "final answer with spaces")
        self.assertRegex(when, r"^\d\d-\d\d \d\d:\d\d$")

    def test_truncation_boundary(self):
        self.write_fork([self.reply("x" * 700)])
        self.assertEqual(relay.last_reply(FORK)[1], "x" * 700)
        self.write_fork([self.reply("x" * 701)])
        self.assertEqual(relay.last_reply(FORK)[1], "x" * 700 + "...")
        self.assertEqual(relay.last_reply(FORK, max_chars=10)[1], "x" * 10 + "...")

    def test_missing_timestamp_gives_question_mark(self):
        self.write_fork([self.reply("hello", ts=None)])
        self.assertEqual(relay.last_reply(FORK), ("?", "hello"))

    def test_only_the_tail_of_a_huge_transcript_is_read(self):
        self.write_fork([self.reply("old")] + ["{}"] * 60_000 + [self.reply("recent")])
        self.assertEqual(relay.last_reply(FORK)[1], "recent")
        self.write_fork([self.reply("too old")] + ["{}" * 100] * 6000)
        self.assertIsNone(relay.last_reply(FORK))


class Guard(RelayCase):
    def run_guard(self, payload):
        stdin = io.StringIO(payload if isinstance(payload, str) else json.dumps(payload))
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(out):
            relay.guard()
        return out.getvalue()

    def context(self, out):
        data = json.loads(out)
        self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "SessionStart")
        return data["hookSpecificOutput"]["additionalContext"]

    def record(self, **over):
        rec = {"session": SID, "name": "Fix the build", "reason": "auth", "when": "2026-11-09 08:20",
               "t": relay.now(), "state": "launched", "relay": FORK[:8], "relay_sid": FORK}
        rec.update(over)
        relay.save(SID + ".json", rec)

    def test_silent_cases(self):
        self.assertEqual(self.run_guard("not json"), "")
        self.assertEqual(self.run_guard([1, 2]), "")
        self.assertEqual(self.run_guard({"session_id": "not-a-uuid"}), "")
        self.assertEqual(self.run_guard({"session_id": SID}), "")           # never relayed
        self.record(t=relay.now() - relay.MAX_AGE_H * 3600 - 10)
        self.assertEqual(self.run_guard({"session_id": SID}), "")           # relay too old

    def test_launched_without_reply_yet(self):
        self.record()
        ctx = self.context(self.run_guard({"session_id": SID}))
        self.assertIn("was cut off on 2026-11-09 08:20", ctx)
        self.assertIn("account login expired", ctx)
        self.assertIn("relay · Fix the build", ctx)
        self.assertIn(f"claude attach {FORK[:8]}", ctx)
        self.assertIn("has not replied yet", ctx)
        self.assertIn("Do NOT run any command", ctx)

    def test_launched_with_reply_is_passed_on(self):
        self.record()
        path = os.path.join(self.projects, "proj", FORK + ".jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "assistant", "timestamp": "2026-11-09T09:00:00Z",
                                "message": {"content": [{"type": "text", "text": "All done."}]}}))
        ctx = self.context(self.run_guard({"session_id": SID}))
        self.assertIn('"All done."', ctx)
        self.assertNotIn("has not replied yet", ctx)

    def test_failed_launch_message(self):
        self.record(state="failed", relay=None, relay_sid=None, reason="dead")
        ctx = self.context(self.run_guard({"session_id": SID}))
        self.assertIn("the launch failed", ctx)
        self.assertIn("process stopped mid-work", ctx)

    def test_output_is_valid_single_json_document(self):
        self.record(name="Sess \"quoted\" é")
        out = self.run_guard({"session_id": SID})
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("é", out)   # ensure_ascii=False
        self.context(out)


class FakeCli:
    """Stand-in for the `claude` CLI: `agents --json` listing and the relay launch."""

    def __init__(self, live, fork_name_prefix=relay.PREFIX):
        self.live = live              # dict sid -> agent, or None for a failing CLI
        self.launches = []
        self.fork_listed = True

    def agents(self):
        return None if self.live is None else dict(self.live)

    def run(self, cmd, **kw):
        self.launches.append(cmd)
        label = cmd[cmd.index("--name") + 1]
        if self.fork_listed:
            self.live[FORK] = {"sessionId": FORK, "name": label, "pid": 4242, "status": "busy"}
        return mock.Mock(returncode=0, stdout=f"backgrounded · {FORK[:8]}\n", stderr="")


class Tick(RelayCase):
    NOW = T0 + 1500   # Desktop left at T0 + 300, 20 min before NOW

    def setUp(self):
        super().setUp()
        self.cli = FakeCli({})
        self.present = False
        for target, new in [
            (relay, mock.patch.object(relay, "now", lambda: self.NOW)),
            (relay, mock.patch.object(relay, "desktop_present", lambda: self.present)),
            (relay, mock.patch.object(relay, "agents", lambda: self.cli.agents())),
            (relay.subprocess, mock.patch.object(relay.subprocess, "run",
                                                 lambda cmd, **kw: self.cli.run(cmd, **kw))),
            (relay, mock.patch.object(relay, "ABSENCE_MIN", 10.0)),
        ]:
            new.start()
            self.addCleanup(new.stop)
        self.set_absent_since(T0 + 300)

    def set_absent_since(self, since):
        relay.save("absence.json", {"since": since})

    def record(self, sid=SID):
        return relay.load(sid + ".json", None)

    def test_relays_a_dead_session_end_to_end(self):
        self.put_transcript("pending_tool.jsonl")
        relay.tick()
        self.assertEqual(len(self.cli.launches), 1)
        cmd = self.cli.launches[0]
        self.assertEqual(cmd[:4], [relay.CLAUDE, "--resume", SID, "--fork-session"])
        self.assertIn("--bg", cmd)
        self.assertEqual(cmd[cmd.index("--model") + 1], "claude-opus-5-5")
        self.assertIn("process stopped mid-work", cmd[-1])
        rec = self.record()
        self.assertEqual((rec["state"], rec["reason"], rec["relay_sid"]), ("launched", "dead", FORK))
        with open(os.path.join(self.home, ".claude", "jobs", "pins.json")) as f:
            self.assertEqual(json.load(f), [FORK[:8]])
        with open(relay.LOG_FILE) as f:
            self.assertIn("relayed (process stopped mid-work)", f.read())

    def test_never_relays_the_same_session_twice(self):
        self.put_transcript("pending_tool.jsonl")
        relay.tick()
        relay.tick()
        relay.tick()
        self.assertEqual(len(self.cli.launches), 1)

    def test_relays_again_when_the_original_moved_on(self):
        path = self.put_transcript("pending_tool.jsonl")
        relay.tick()
        del self.cli.live[FORK]
        with open(path, "a") as f:
            f.write(json.dumps({"type": "user", "timestamp": "2026-11-09T08:20:00Z",
                                "message": {"role": "user", "content": [
                                    {"type": "tool_result", "tool_use_id": "t1", "content": "x"}]}}) + "\n")
            f.write(json.dumps({"type": "assistant", "timestamp": "2026-11-09T08:21:00Z",
                                "message": {"role": "assistant", "stop_reason": "tool_use",
                                            "content": [{"type": "tool_use", "id": "t2"}]}}) + "\n")
        os.utime(path, (T0 + 1300, T0 + 1300))
        relay.tick()
        self.assertEqual(len(self.cli.launches), 2)

    def test_no_relay_when_cli_listing_fails(self):
        self.put_transcript("pending_tool.jsonl")
        self.cli.live = None
        relay.tick()
        self.assertEqual(self.cli.launches, [])
        self.assertIsNone(self.record())

    def test_no_relay_while_desktop_is_present(self):
        self.put_transcript("pending_tool.jsonl")
        self.present = True
        relay.tick()
        self.assertEqual(self.cli.launches, [])
        self.assertIsNone(relay.load("absence.json", {})["since"])

    def test_absence_below_threshold_waits_then_relays(self):
        self.put_transcript("pending_tool.jsonl")
        self.set_absent_since(self.NOW - 9 * 60)
        relay.tick()
        self.assertEqual(self.cli.launches, [])
        self.set_absent_since(self.NOW - 10 * 60)     # exactly ABSENCE_MIN
        relay.tick()
        self.assertEqual(len(self.cli.launches), 1)

    def test_first_absent_pass_records_the_start_and_relays_nothing(self):
        self.put_transcript("pending_tool.jsonl")
        os.remove(os.path.join(relay.STATE_DIR, "absence.json"))
        relay.tick()
        self.assertEqual(relay.load("absence.json", {})["since"], self.NOW)
        self.assertEqual(self.cli.launches, [])

    def test_status_only_does_not_write_state(self):
        self.put_transcript("pending_tool.jsonl")
        self.set_absent_since(T0 + 300)
        before = sorted(os.listdir(relay.STATE_DIR))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            relay.tick(status_only=True)
        self.assertEqual(sorted(os.listdir(relay.STATE_DIR)), before)
        self.assertEqual(relay.load("absence.json", {})["since"], T0 + 300)
        self.assertEqual(self.cli.launches, [])
        self.assertIn(f"{SID[:8]}", out.getvalue())
        self.assertIn("-> dead", out.getvalue())

    def test_dry_run_relays_nothing_and_records_nothing(self):
        self.put_transcript("pending_tool.jsonl")
        with mock.patch.object(relay, "DRY", True):
            relay.tick()
        self.assertEqual(self.cli.launches, [])
        self.assertIsNone(self.record())

    def test_only_desktop_sessions_are_considered(self):
        dst = self.put_transcript("pending_tool.jsonl")
        with open(dst, encoding="utf-8") as f:
            text = f.read().replace("claude-desktop", "cli")
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
        relay.tick()
        self.assertEqual(self.cli.launches, [])
        with mock.patch.object(relay, "TEST_IDS", {SID}):
            relay.tick()
        self.assertEqual(len(self.cli.launches), 1)

    def test_relayed_copies_are_never_relayed_in_turn(self):
        self.put_transcript("pending_tool.jsonl")
        self.cli.live[SID] = {"sessionId": SID, "name": relay.PREFIX + "x", "pid": 1, "status": "busy"}
        relay.tick()
        self.assertEqual(self.cli.launches, [])

    def test_finished_and_non_uuid_transcripts_are_left_alone(self):
        self.put_transcript("finished.jsonl")
        self.put_transcript("pending_tool.jsonl", sid="not-a-session-id")
        relay.tick()
        self.assertEqual(self.cli.launches, [])

    def test_stale_transcript_not_even_examined(self):
        self.put_transcript("pending_tool.jsonl", mtime=self.NOW - 25 * 3600)
        relay.tick()
        self.assertEqual(self.cli.launches, [])

    def test_failed_launch_is_retried_up_to_max_attempts(self):
        self.put_transcript("pending_tool.jsonl")
        self.cli.fork_listed = False      # the copy never shows up in `claude agents`
        for _ in range(relay.MAX_ATTEMPTS + 2):
            relay.tick()
        self.assertEqual(len(self.cli.launches), relay.MAX_ATTEMPTS)
        rec = self.record()
        self.assertEqual((rec["state"], rec["attempts"]), ("failed", relay.MAX_ATTEMPTS))

    def test_existing_copy_with_same_label_is_attached_not_relaunched(self):
        self.put_transcript("pending_tool.jsonl")
        label = (relay.PREFIX + "Fix the build")[:60]
        self.cli.live[FORK] = {"sessionId": FORK, "name": label, "pid": 1, "status": "busy"}
        # the copy itself is skipped, the original is still decided: but the label matches
        self.put_transcript("pending_tool.jsonl")
        with open(os.path.join(self.projects, "proj", SID + ".jsonl"), "a") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Fix the build"}) + "\n")
        relay.tick()
        self.assertEqual(self.cli.launches, [])
        self.assertEqual(self.record()["relay_sid"], FORK)

    def test_one_broken_session_does_not_block_the_others(self):
        self.put_transcript("pending_tool.jsonl", sid=SID)
        self.put_transcript("pending_tool.jsonl", sid=SID2)
        real = relay.analyze_file

        def flaky(path):
            if SID in path:
                raise RuntimeError("boom")
            return real(path)

        with mock.patch.object(relay, "analyze_file", flaky):
            relay.tick()
        self.assertEqual(len(self.cli.launches), 1)
        self.assertEqual(self.cli.launches[0][2], SID2)

    def test_auth_relay_terminates_the_original_process_only_after_the_copy_exists(self):
        self.put_transcript("synthetic_model.jsonl")
        self.cli.live[SID] = {"sessionId": SID, "name": "orig", "pid": 31337, "status": "busy"}
        with mock.patch.object(relay, "pid_alive", return_value=True), \
                mock.patch.object(relay.os, "kill") as kill:
            relay.tick()
        kill.assert_called_once_with(31337, relay.signal.SIGTERM)

    def test_auth_relay_keeps_the_original_when_launch_failed(self):
        self.put_transcript("synthetic_model.jsonl")
        self.cli.fork_listed = False
        self.cli.live[SID] = {"sessionId": SID, "name": "orig", "pid": 31337, "status": "busy"}
        with mock.patch.object(relay, "pid_alive", return_value=True), \
                mock.patch.object(relay.os, "kill") as kill:
            relay.tick()
        kill.assert_not_called()


class Cli(unittest.TestCase):
    def test_builtin_self_test_passes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(relay.self_test(), 0)

    def test_test_subcommand_exits_0(self):
        import subprocess
        p = subprocess.run([sys.executable, "-B", RELAY_PATH, "test"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_unknown_subcommand_prints_usage_and_exits_2(self):
        import subprocess
        p = subprocess.run([sys.executable, "-B", RELAY_PATH, "bogus"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("devbox-relay", p.stdout)


if __name__ == "__main__":
    unittest.main()
