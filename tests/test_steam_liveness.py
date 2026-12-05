import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location("steam_liveness", Path(__file__).with_name("steam_liveness.py"))
LIVE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LIVE)


class SteamLivenessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.home = self.root / "home"
        self.proc = self.root / "proc"
        (self.home / ".steam").mkdir(parents=True)
        self.proc.mkdir()
        (self.home / ".steam/steam.pid").write_text("100")
        self.seed(100, "steam", started=10, token="fixture")
        self.seed(200, "steamwebhelper", started=20, arguments=["-steampid=100"])

    def seed(self, pid, name, state="S", started=20, token="", arguments=None):
        directory = self.proc / str(pid)
        directory.mkdir(exist_ok=True)
        executable = self.home / name
        executable.touch()
        (directory / "exe").unlink(missing_ok=True)
        (directory / "exe").symlink_to(executable)
        fields = [state, *(["0"] * 18), str(started)]
        (directory / "stat").write_text(f"{pid} ({name}) " + " ".join(fields))
        (directory / "environ").write_bytes(f"{LIVE.TOKEN_ENV}={token}\0".encode())
        (directory / "cmdline").write_bytes("\0".join([str(executable), *(arguments or []), ""]).encode())

    def test_valid_fixture_steam_and_referenced_live_helper(self):
        proof = LIVE.live_helper(self.home, "fixture", self.proc)
        self.assertEqual((proof["steam_pid"], proof["helper_pid"]), (100, 200))
        self.assertEqual(proof["helper_exe"], str(self.home / "steamwebhelper"))

    def test_running_to_sleeping_state_transition_is_still_live(self):
        read_process = LIVE.process
        calls = {}

        def transition(proc, pid):
            proof = read_process(proc, pid)
            calls[pid] = calls.get(pid, 0) + 1
            return dict(proof, state="R" if calls[pid] == 1 else "S")

        with mock.patch.object(LIVE, "process", side_effect=transition):
            self.assertIsNotNone(LIVE.live_helper(self.home, "fixture", self.proc))

    def test_zombie_or_dead_helper_or_steam_is_not_live(self):
        for state in ("Z", "X", "x"):
            for pid, name in ((100, "steam"), (200, "steamwebhelper")):
                with self.subTest(state=state, pid=pid):
                    self.seed(pid, name, state=state, started=20, token="fixture", arguments=["-steampid=100"])
                    self.assertIsNone(LIVE.live_helper(self.home, "fixture", self.proc))
                    self.seed(100, "steam", started=10, token="fixture")
                    self.seed(200, "steamwebhelper", started=20, arguments=["-steampid=100"])

    def test_stale_pidfile_wrong_token_reference_or_executable_is_rejected(self):
        (self.home / ".steam/steam.pid").write_text("999")
        self.assertIsNone(LIVE.live_helper(self.home, "fixture", self.proc))
        (self.home / ".steam/steam.pid").write_text("100")
        self.assertIsNone(LIVE.live_helper(self.home, "old-fixture", self.proc))
        self.seed(200, "steamwebhelper", arguments=["-steampid=999"])
        self.assertIsNone(LIVE.live_helper(self.home, "fixture", self.proc))
        self.seed(200, "steamwebhelper", started=5, arguments=["-steampid=100"])
        self.assertIsNone(LIVE.live_helper(self.home, "fixture", self.proc))
        self.seed(200, "unrelated", arguments=["-steampid=100"])
        self.assertIsNone(LIVE.live_helper(self.home, "fixture", self.proc))
        self.seed(200, "steamwebhelper", arguments=["-steampid=100"])
        (self.proc / "200/exe").unlink()
        outside = self.root / "steamwebhelper"
        outside.touch()
        (self.proc / "200/exe").symlink_to(outside)
        self.assertIsNone(LIVE.live_helper(self.home, "fixture", self.proc))

    def wait(self, proofs, timeout=12):
        clock = [0]
        with mock.patch.object(LIVE, "live_helper", side_effect=proofs), \
                mock.patch.object(LIVE.time, "monotonic", side_effect=lambda: clock[0]), \
                mock.patch.object(LIVE.time, "sleep", side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
            return LIVE.wait_for_live(self.home, "fixture", timeout=timeout, stable_seconds=5)

    def test_requires_five_consecutive_seconds_and_resets_after_missing_or_reused_pid(self):
        proof = LIVE.live_helper(self.home, "fixture", self.proc)
        result = self.wait([proof] * 4 + [None] + [proof] * 6)
        self.assertEqual(result["stable_seconds"], 5)
        self.assertEqual(result["samples"], 6)
        reused = dict(proof, helper_started=30)
        result = self.wait([proof] * 4 + [reused] * 6)
        self.assertEqual(result["helper_started"], 30)
        self.assertEqual(result["samples"], 6)

    def test_one_live_sample_or_only_stale_zombie_samples_cannot_pass(self):
        proof = LIVE.live_helper(self.home, "fixture", self.proc)
        for proofs in ([proof] + [None] * 5, [None] * 6):
            with self.subTest(proofs=proofs), self.assertRaises(RuntimeError):
                self.wait(proofs, timeout=6)
