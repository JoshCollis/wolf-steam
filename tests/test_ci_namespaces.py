import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CINamespaceTests(unittest.TestCase):
    def exercise(self, baseline=False, hosted=True, restricted=True, retry=True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tests").mkdir()
            (root / "bin").mkdir()
            for name in ("ci-scout-preflight.sh", "ci-scout-cleanup.sh"):
                shutil.copyfile(ROOT / "tests" / name, root / "tests" / name)
            (root / "tests/scout-preflight.sh").write_text(
                '#!/bin/bash\nprintf "%s\\n" "$WOLF_STEAM_TEST_APPARMOR_PROFILE" >>"$PROBE_LOG"\n'
                'if [ "$WOLF_STEAM_TEST_APPARMOR_PROFILE" = unconfined ]; then exit "$BASELINE"; fi\n'
                'exit "$RETRY"\n')
            commands = {
                "docker": '#!/bin/bash\nexit 0\n',
                "sysctl": '#!/bin/bash\n[ "$1" != -w ] || exit 99\nprintf "%s\\n" "$RESTRICTED"\n',
                "sudo": '#!/bin/bash\nprintf "%s\\n" "$*" >>"$SUDO_LOG"\nexit 0\n',
            }
            for name, text in commands.items():
                path = root / "bin" / name
                path.write_text(text)
                path.chmod(0o755)
            envfile = root / "env"
            envfile.touch()
            environment = dict(os.environ, PATH=str(root / "bin") + ":" + os.environ["PATH"],
                BASELINE="0" if baseline else "71", RETRY="0" if retry else "71",
                RESTRICTED="1" if restricted else "0", PROBE_LOG=str(root / "probes"),
                SUDO_LOG=str(root / "sudo"), GITHUB_ENV=str(envfile), RUNNER_TEMP=str(root),
                GITHUB_ACTIONS="true", RUNNER_ENVIRONMENT="github-hosted" if hosted else "self-hosted",
                RUNNER_OS="Linux", GITHUB_RUN_ID="123", GITHUB_RUN_ATTEMPT="1")
            run = subprocess.run(["bash", str(root / "tests/ci-scout-preflight.sh")],
                                 env=environment, capture_output=True, text=True)
            exports = envfile.read_text()
            calls = (root / "sudo").read_text() if (root / "sudo").exists() else ""
            probes = (root / "probes").read_text().splitlines()
            policies = [p.read_text() for p in root.glob("wolf-steam-ci-userns.*")]
            if exports:
                cleanup_env = dict(environment, **dict(line.split("=", 1) for line in exports.splitlines()))
                cleanup = subprocess.run(["bash", str(root / "tests/ci-scout-cleanup.sh")],
                                         env=cleanup_env, capture_output=True)
                self.assertEqual(cleanup.returncode, 0)
                self.assertIn("apparmor_parser -R -K", (root / "sudo").read_text())
            return run, exports, calls, probes, policies

    def test_working_baseline_changes_no_policy(self):
        run, exports, calls, probes, policies = self.exercise(baseline=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((exports, calls, probes, policies), ("", "", ["unconfined"], []))

    def test_failure_is_red_on_self_hosted_or_without_matching_restriction(self):
        for kwargs in (dict(hosted=False), dict(restricted=False)):
            run, exports, calls, probes, policies = self.exercise(**kwargs)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual((exports, probes, policies), ("", ["unconfined"], []))
            self.assertNotIn("apparmor_parser", calls)

    def test_only_ephemeral_profile_changes_and_exact_recheck_must_pass(self):
        for retry in (True, False):
            run, exports, calls, probes, policies = self.exercise(retry=retry)
            self.assertEqual(run.returncode == 0, retry)
            self.assertEqual(probes, ["unconfined", "wolf-steam-ci-userns-123-1"])
            self.assertIn("apparmor_parser -r -K", calls)
            self.assertIn("WOLF_STEAM_CI_APPARMOR_FILE=", exports)
            self.assertEqual(len(policies), 1)
            self.assertIn("flags=(default_allow)", policies[0])
            self.assertIn("userns,", policies[0])

    def test_preflight_cleanup_and_full_gates_precede_publication(self):
        workflow = (ROOT / ".github/workflows/image.yml").read_text()
        self.assertLess(workflow.index("bash tests/ci-scout-preflight.sh"), workflow.index("bash tests/verify-image.sh"))
        self.assertLess(workflow.index("bash tests/ci-scout-cleanup.sh"), workflow.index("- name: Log in to GHCR"))
        self.assertIn("if: always()", workflow)
        script = (ROOT / "tests/ci-scout-preflight.sh").read_text()
        for forbidden in ("sysctl -w", "--privileged", "--cap-add", "--no-sandbox"):
            self.assertNotIn(forbidden, script)
