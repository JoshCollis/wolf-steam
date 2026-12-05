import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_loader("steam_launch", importlib.machinery.SourceFileLoader(
    "steam_launch", str(ROOT / "scripts/steam-launch")))
LAUNCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LAUNCH)


class SteamHomeTests(unittest.TestCase):
    def test_launch_preserves_environment_and_update_wrapper(self):
        import os
        home = Path("/home/retro")
        runtime = home / ".steam"
        environment = dict(HOME=str(home), XDG_DATA_HOME=str(home / ".local/share"),
                           STEAM_COMPAT_CLIENT_INSTALL_PATH=str(runtime / "steam"))
        with mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch.object(LAUNCH.os, "getuid", return_value=1000), \
                mock.patch.object(LAUNCH, "prepare_home", return_value=runtime), \
                mock.patch.object(LAUNCH.os, "chdir") as chdir, \
                mock.patch.object(LAUNCH.os, "execv") as execute, \
                mock.patch.object(LAUNCH.sys, "argv", ["steam-launch", "-gamepadui", "-steamos3"]):
            LAUNCH.main()
            chdir.assert_called_once_with(runtime)
            execute.assert_called_once_with(str(runtime / "steam.sh"),
                [str(runtime / "steam.sh"), "-nominidumps", "-nobreakpad", "-gamepadui", "-steamos3"])
            self.assertEqual(os.environ["STEAMSCRIPT"], str(ROOT / "scripts/steam-launch"))
            for name, value in environment.items():
                self.assertEqual(os.environ[name], value)

    def test_exact_deployed_ubuntu_split_runtime_and_data_roots(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            runtime = home / ".steam"
            runtime.mkdir()
            (runtime / "steam.sh").write_text("#!/bin/bash\n")
            (runtime / "ubuntu12_32").mkdir()
            (runtime / "ubuntu12_32/steam").write_text("runtime-binary")
            (runtime / "root").symlink_to(runtime)
            (runtime / "debian-installation").mkdir()
            data = runtime / "steam"
            (data / "steamapps/compatdata/3240220/pfx").mkdir(parents=True)
            (data / "steamapps/appmanifest_3240220.acf").write_text("game-manifest")
            (data / "steamapps/libraryfolders.vdf").write_text(str(data))
            (data / "config").mkdir()
            (data / "config/config.vdf").write_text("user-config")
            (data / "userdata").mkdir()
            files = [p for p in runtime.rglob("*") if p.is_file()]
            before = {p: (p.stat().st_ino, p.read_bytes()) for p in files}
            with mock.patch.object(LAUNCH.subprocess, "run") as download:
                self.assertEqual(LAUNCH.prepare_home(home), runtime)
                self.assertEqual(LAUNCH.prepare_home(home), runtime)
                download.assert_not_called()
            self.assertTrue(data.is_dir())
            self.assertFalse(data.is_symlink())
            self.assertEqual((runtime / "root").readlink(), runtime)
            self.assertEqual(before, {p: (p.stat().st_ino, p.read_bytes()) for p in files})
            self.assertFalse((home / ".local/share/Steam").exists())

    def install(self, path):
        path.mkdir(parents=True, exist_ok=True)
        (path / "steam.sh").write_text("#!/bin/bash\n")
        (path / "steamapps/compatdata/123/pfx").mkdir(parents=True)
        (path / "steamapps/compatdata/123/pfx/sentinel").write_text("unchanged")

    def test_used_ubuntu_and_classic_and_xdg_homes_reused_in_place(self):
        for relative in (".steam/debian-installation", "Steam", ".local/share/Steam", ".steam/steam"):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                target = home / relative
                self.install(target)
                (home / ".steam").mkdir(exist_ok=True)
                (home / ".steam/root").symlink_to(target)
                inode = (target / "steamapps/compatdata/123/pfx/sentinel").stat().st_ino
                with mock.patch.object(LAUNCH.subprocess, "run") as download:
                    self.assertEqual(LAUNCH.prepare_home(home), target)
                    self.assertEqual(LAUNCH.prepare_home(home), target)
                    download.assert_not_called()
                self.assertEqual((home / ".steam/steam").resolve(), target)
                self.assertEqual((target / "steamapps/compatdata/123/pfx/sentinel").stat().st_ino, inode)

    def test_fresh_home_bootstraps_from_inherited_package(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with mock.patch.object(LAUNCH.subprocess, "run") as extract:
                target = LAUNCH.prepare_home(home)
                extract.assert_called_once_with(["tar", "xJf", "/usr/lib/steam/bootstraplinux_ubuntu12_32.tar.xz",
                                                 "-C", str(target)], check=True)
            self.assertEqual((home / ".steam/root").resolve(), target)
            self.assertEqual((home / ".steam/steam").resolve(), target)

    def test_conflicting_installations_or_aliases_refused_without_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            self.install(home / ".steam/debian-installation")
            self.install(home / ".local/share/Steam")
            with self.assertRaisesRegex(RuntimeError, "Multiple distinct"):
                LAUNCH.prepare_home(home)
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            self.install(home / ".local/share/Steam")
            (home / ".steam").mkdir()
            (home / ".steam/root").symlink_to(home / "missing")
            with self.assertRaisesRegex(RuntimeError, "refusing to replace"):
                LAUNCH.prepare_home(home)
            self.assertEqual((home / ".steam/root").readlink(), home / "missing")
