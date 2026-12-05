import importlib.util
import pathlib
import re
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("package_evidence", ROOT / "build/package-evidence.py")
EVIDENCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EVIDENCE)


class RefreshPolicyTests(unittest.TestCase):
    def test_support_gate_release_and_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            release = pathlib.Path(directory) / "os-release"
            for distro, version, day, end, stable, supported in [
                ("fedora", "45", "2026-12-05", "2027-12-08", "stable", True),
                ("fedora", "45", "2027-12-08", "2027-12-08", "stable", True),
                ("fedora", "45", "2027-12-09", "2027-12-08", "stable", False),
                ("fedora", "46", "2026-12-05", "2028-01-01", "stable", False),
                ("fedora", "45", "2026-12-05", "", "stable", False),
                ("fedora", "45", "2026-12-05", "2027-12-08", "development", False),
                ("ubuntu", "26.04", "2026-12-05", "2027-12-08", "stable", False),
                ("fedora", "45", "", "2027-12-08", "stable", False),
            ]:
                with self.subTest(distro=distro, version=version, day=day, end=end, stable=stable):
                    release.write_text(f'ID={distro}\nVERSION_ID="{version}"\nSUPPORT_END="{end}"\nRELEASE_TYPE={stable}\n')
                    result = subprocess.run(["bash", str(ROOT / "build/check-support.sh"), str(release), day],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, supported, result.stderr)

    def test_both_stages_share_pinned_official_fedora_and_refresh(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.assertRegex(dockerfile, r"ARG BASE_IMAGE=ghcr.io/games-on-whales/steam:fedora@sha256:[0-9a-f]{64}\n")
        self.assertEqual(re.findall(r"^FROM (.*)$", dockerfile, re.M),
                         ["${BASE_IMAGE} AS probe-builder", "${BASE_IMAGE} AS runtime"])
        for stage in dockerfile.split("FROM ${BASE_IMAGE}")[1:]:
            self.assertIn("bash /tmp/check-support.sh", stage)
            self.assertIn('test "$(uname -m)" = x86_64', stage)
            self.assertIn("dnf -y --refresh --setopt=*.skip_if_unavailable=False upgrade", stage)
            self.assertLess(stage.index(" upgrade "), stage.index("dnf -y install"))
        for package in ("mesa-vulkan-drivers", "mesa-dri-drivers", "vulkan-loader"):
            for arch in ("x86_64", "i686"):
                self.assertIn(f"{package}.{arch}", dockerfile)
        self.assertNotRegex(dockerfile, r"dnf .*install .* steam(?: |$)")
        self.assertIn("install -m 755 /tmp/gow-bwrap /usr/bin/bwrap", dockerfile)
        self.assertIn('test -z "$(getcap /usr/bin/gamescope)"', dockerfile)
        self.assertLess(dockerfile.index("python3 /tmp/package-evidence.py"), dockerfile.index("dnf clean all"))
        for label in ("base.name=$BASE_IMAGE", "base.digest=$BASE_DIGEST", "revision=$IMAGE_REVISION"):
            self.assertIn("org.opencontainers.image." + label, dockerfile)

    def test_resolver_pins_platform_and_fails_closed(self):
        import json
        import os
        with tempfile.TemporaryDirectory() as directory:
            docker = pathlib.Path(directory) / "docker"
            docker.write_text('#!/bin/bash\nprintf "%s" "$MANIFEST"\n')
            docker.chmod(0o755)
            digest = "sha256:" + "a" * 64
            entry = dict(platform=dict(os="linux", architecture="amd64"), digest=digest)
            for manifest, valid in [
                (dict(manifests=[entry]), True),
                (dict(manifests=[entry, entry]), False),
                (dict(manifests=[]), False),
                (dict(manifests=[dict(entry, digest="not-a-digest")]), False),
                (dict(manifests=[dict(entry, platform=dict(os="linux", architecture="arm64"))]), False),
                ({}, False),
            ]:
                result = subprocess.run(["bash", str(ROOT / "build/resolve-base.sh")],
                                        env={**os.environ, "PATH": directory + ":" + os.environ["PATH"],
                                             "MANIFEST": json.dumps(manifest)}, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, valid, result.stderr)
                if valid:
                    self.assertEqual(result.stdout.strip(), "ghcr.io/games-on-whales/steam:fedora@" + digest)
            docker.write_text("#!/bin/bash\nexit 42\n")
            result = subprocess.run(["bash", str(ROOT / "build/resolve-base.sh")],
                                    env={**os.environ, "PATH": directory + ":" + os.environ["PATH"]},
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    def test_only_main_publishes_exact_tested_image_with_unique_run_tag(self):
        workflow = (ROOT / ".github/workflows/image.yml").read_text()
        gate = "if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'"
        self.assertIn("cron: '43 5 * * 1'", workflow)
        self.assertEqual(workflow.count(gate), 2)
        self.assertLess(workflow.index("run: bash tests/verify-image.sh"), workflow.index("- name: Log in to GHCR"))
        self.assertIn("IMAGE: wolf-steam:ci", workflow)
        self.assertEqual(workflow.count("docker build --"), 1)
        self.assertIn("docker build --platform linux/amd64 --pull --no-cache", workflow)
        self.assertNotIn("cache-from", workflow)
        self.assertIn('docker tag wolf-steam:ci "${image}:${tag}"', workflow)
        self.assertIn('for tag in "sha-${REVISION}" main latest "$RUN_TAG"', workflow)
        self.assertIn("RUN_TAG: run-${{ github.run_id }}-${{ github.run_attempt }}", workflow)
        for uses in re.findall(r"uses: (\S+)", workflow):
            self.assertRegex(uses, r"@[0-9a-f]{40}$")

    def test_schedule_resolves_fedora_each_run_without_silent_fallback(self):
        workflow = (ROOT / ".github/workflows/image.yml").read_text()
        self.assertIn("cron: '43 5 * * 1'", workflow)
        self.assertIn("base=$(bash build/resolve-base.sh)", workflow)
        self.assertIn('--build-arg BASE_IMAGE="$base" --build-arg BASE_DIGEST="${base#*@}"', workflow)
        self.assertNotIn("ubuntu:26.04", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertNotIn("continue-on-error", workflow)

    def collect(self, candidate="0:1.2-1.fc45", installed=None, audit_error=False):
        if installed is None:
            installed = "vulkan-loader\t0:1.2-1.fc45\tx86_64\nvulkan-loader\t0:1.2-1.fc45\ti686\n"

        def command(*args):
            if args == ("dnf", "check"):
                if audit_error:
                    raise subprocess.CalledProcessError(1, args)
                return ""
            if "--installed" in args:
                return installed
            return f"vulkan-loader\t{candidate}\tx86_64\nvulkan-loader\t{candidate}\ti686\n"

        with mock.patch.object(EVIDENCE, "command", side_effect=command):
            return EVIDENCE.collect()

    def test_candidate_evidence_includes_each_architecture(self):
        packages, policies = self.collect()
        self.assertEqual([package["architecture"] for package in packages], ["x86_64", "i686"])
        self.assertTrue(all(package["installed"] == package["candidate"] for package in packages))
        self.assertIn("i686", policies)

    def test_stale_or_missing_candidate_fails(self):
        for candidate in ("0:1.3-1.fc45", ""):
            with self.subTest(candidate=candidate), self.assertRaises(RuntimeError):
                self.collect(candidate=candidate)

    def test_incomplete_or_empty_package_state_fails(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.collect(audit_error=True)
        with self.assertRaises(RuntimeError):
            self.collect(installed="")
